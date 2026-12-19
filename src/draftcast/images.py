"""Validate a complete upload before writing any pages."""

from __future__ import annotations

import base64
import io
import struct
import zlib
from pathlib import Path

MAX_BYTES = 32 * 1024 * 1024
MAX_PIXELS = 40_000_000


def _png(raw):
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected a PNG image")
    pos = 8
    size = None
    compressed = bytearray()
    while pos + 12 <= len(raw):
        length, tag = struct.unpack_from(">I4s", raw, pos)
        end = pos + length + 8
        if end + 4 > len(raw) or zlib.crc32(raw[pos + 4 : end]) != int.from_bytes(
            raw[end : end + 4], "big"
        ):
            raise ValueError("Damaged PNG chunk")
        data = raw[pos + 8 : end]
        if tag == b"IHDR" and pos == 8 and length == 13:
            w, h, depth, color, comp, filt, interlace = struct.unpack(">IIBBBBB", data)
            channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color)
            if (
                not channels
                or depth not in (1, 2, 4, 8, 16)
                or comp
                or filt
                or interlace
                or not 0 < w * h <= 12_000_000
            ):
                raise ValueError("Unsupported PNG format or dimensions")
            size = (w, h)
            stride = 1 + (w * depth * channels + 7) // 8
        elif tag == b"IDAT":
            compressed.extend(data)
        elif tag == b"IEND" and size and not length and end + 4 == len(raw):
            decoder = zlib.decompressobj()
            expected = stride * h
            try:
                pixels = decoder.decompress(compressed, expected + 1)
            except zlib.error as exc:
                raise ValueError("Damaged image data") from exc
            if (
                len(pixels) != expected
                or not decoder.eof
                or decoder.unused_data
                or any(x > 4 for x in pixels[::stride])
            ):
                raise ValueError("Invalid PNG scanlines")
            return size
        pos = end + 4
    raise ValueError("Incomplete PNG")


def decode_pages(pages):
    if not isinstance(pages, list) or not 1 <= len(pages) <= 24:
        raise ValueError("Submit between 1 and 24 pages")
    result = []
    count = pixels = 0
    for page in pages:
        if not isinstance(page, str):
            raise ValueError("Expected base64 images")
        count += len(page)
        if count > MAX_BYTES:
            raise ValueError("Submission exceeds 32 MiB")
        header, _, payload = page.rpartition(",")
        if header not in (
            "",
            "data:image/png;base64",
            "data:image/jpeg;base64",
            "data:image/jpg;base64",
        ):
            raise ValueError("Invalid image type")
        raw = base64.b64decode(payload, validate=True)
        if "jp" in header:
            try:
                from PIL import Image
            except ImportError as exc:
                raise ValueError("JPEG requires Pillow") from exc
            try:
                with Image.open(io.BytesIO(raw), formats=["JPEG"]) as im:
                    w, h = im.size
                    if w * h > 12_000_000:
                        raise ValueError("JPEG too large")
                    im.load()
            except (OSError, Image.DecompressionBombError) as exc:
                raise ValueError("JPEG requires Pillow and a valid image") from exc
            ext = "jpg"
        else:
            w, h = _png(raw)
            ext = "png"
        pixels += w * h
        if pixels > MAX_PIXELS:
            raise ValueError("Too many pixels; send fewer pages")
        result.append((ext, raw))
    return result


def stitch_pages_vertically(paths: list[Path], out_path: Path) -> Path | None:
    """Stack multiple canvas page PNGs vertically if Pillow is installed."""
    if len(paths) <= 1:
        return paths[0]
    try:
        from PIL import Image

        imgs = [Image.open(p).convert("RGB") for p in paths]
        width = max(im.width for im in imgs)
        gap = 18
        total_h = sum(im.height for im in imgs) + gap * (len(imgs) - 1)
        if total_h * width > MAX_PIXELS:
            return None
        canvas = Image.new("RGB", (width, total_h), (226, 232, 240))
        y = 0
        for im in imgs:
            x = (width - im.width) // 2
            canvas.paste(im, (x, y))
            y += im.height + gap
        canvas.save(out_path, "PNG", optimize=True)
        return out_path
    except (ImportError, OSError, ValueError, MemoryError):
        out_path.unlink(missing_ok=True)
        return None
