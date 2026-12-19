"""Self-contained ISO/IEC 18004 QR Code encoder (Byte mode, ECC Level L, V1-V6).

Zero third-party dependencies. Supports up to 134 UTF-8 bytes, which easily
covers any LAN pairing URL (e.g. ``http://192.168.1.42:8765/?token=...``).
Renders both compact Unicode half-block terminal QR codes and clean SVG.
"""

from __future__ import annotations

import struct
import zlib
from typing import List, Tuple

# (version, total_codewords, ec_codewords_per_block, num_blocks, alignment_centers)
# All values strictly follow ISO/IEC 18004 Table 7 & Table 9 for Error Correction Level L.
_VERSION_SPECS: List[Tuple[int, int, int, int, Tuple[int, ...]]] = [
    (1, 26, 7, 1, ()),
    (2, 44, 10, 1, (6, 18)),
    (3, 70, 15, 1, (6, 22)),
    (4, 100, 20, 1, (6, 26)),
    (5, 134, 26, 1, (6, 30)),
    (6, 172, 18, 2, (6, 34)),
]

# Precomputed GF(256) exp/log tables for primitive polynomial x^8 + x^4 + x^3 + x^2 + 1 (0x11d)
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> List[int]:
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, coeff in enumerate(poly):
            nxt[j] ^= coeff
            nxt[j + 1] ^= _gf_mul(coeff, root)
        poly = nxt
    return poly


def _rs_encode(data: List[int], ec_count: int) -> List[int]:
    gen = _rs_generator(ec_count)
    rem = list(data) + [0] * ec_count
    for i in range(len(data)):
        coef = rem[i]
        if coef != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], coef)
    return rem[len(data) :]


def _format_bits(mask: int) -> int:
    """Compute 15-bit BCH(15, 5) format info for ECC Level L (01) and mask (0..7)."""
    # Level L indicator = 0b01
    data = (0b01 << 3) | (mask & 0b111)
    rem = data << 10
    generator = 0b10100110111
    for bit in range(14, 9, -1):
        if rem & (1 << bit):
            rem ^= generator << (bit - 10)
    return ((data << 10) | rem) ^ 0b101010000010010


def _encode_data_codewords(payload: bytes) -> Tuple[int, List[int], Tuple[int, ...]]:
    for version, total_cw, ec_per_block, num_blocks, align in _VERSION_SPECS:
        data_cw_total = total_cw - ec_per_block * num_blocks
        # Byte mode (4 bits) + 8-bit char count (versions 1-9) + payload + terminator
        if len(payload) <= data_cw_total - 2:
            bits: List[int] = []

            def push(val: int, width: int) -> None:
                for shift in range(width - 1, -1, -1):
                    bits.append((val >> shift) & 1)

            push(0b0100, 4)  # Byte mode indicator
            push(len(payload), 8)
            for b in payload:
                push(b, 8)

            cap_bits = data_cw_total * 8
            term = min(4, cap_bits - len(bits))
            push(0, term)
            while len(bits) % 8 != 0:
                bits.append(0)

            codewords = []
            for i in range(0, len(bits), 8):
                val = 0
                for bit in bits[i : i + 8]:
                    val = (val << 1) | bit
                codewords.append(val)

            pad_bytes = (0xEC, 0x11)
            p_idx = 0
            while len(codewords) < data_cw_total:
                codewords.append(pad_bytes[p_idx & 1])
                p_idx += 1

            # Split into blocks and interleave (all V1-V6 Level L blocks are equal size)
            block_size = data_cw_total // num_blocks
            data_blocks = [
                codewords[i * block_size : (i + 1) * block_size]
                for i in range(num_blocks)
            ]
            ec_blocks = [_rs_encode(blk, ec_per_block) for blk in data_blocks]

            interleaved: List[int] = []
            for i in range(block_size):
                for blk in data_blocks:
                    interleaved.append(blk[i])
            for i in range(ec_per_block):
                for blk in ec_blocks:
                    interleaved.append(blk[i])

            return version, interleaved, align

    raise ValueError(f"Payload too long for QR V1-V6 ({len(payload)} bytes; max 134)")


def _make_function_matrix(
    version: int, align_centers: Tuple[int, ...]
) -> Tuple[List[List[int]], List[List[bool]]]:
    size = 17 + 4 * version
    grid = [[0] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, val: int) -> None:
        if 0 <= r < size and 0 <= c < size:
            grid[r][c] = val
            is_func[r][c] = True

    def draw_finder(top: int, left: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if not (0 <= r < size and 0 <= c < size):
                    continue
                if dr in (-1, 7) or dc in (-1, 7):
                    set_func(r, c, 0)
                elif dr in (0, 6) or dc in (0, 6):
                    set_func(r, c, 1)
                elif 2 <= dr <= 4 and 2 <= dc <= 4:
                    set_func(r, c, 1)
                else:
                    set_func(r, c, 0)

    draw_finder(0, 0)
    draw_finder(0, size - 7)
    draw_finder(size - 7, 0)

    # Timing patterns
    for i in range(8, size - 8):
        bit = 1 if (i % 2 == 0) else 0
        set_func(6, i, bit)
        set_func(i, 6, bit)

    # Alignment patterns
    for cy in align_centers:
        for cx in align_centers:
            if is_func[cy][cx]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = 1 if max(abs(dr), abs(dc)) in (0, 2) else 0
                    set_func(cy + dr, cx + dc, val)

    # Dark module
    set_func(4 * version + 9, 8, 1)

    # Reserve format info strips
    for i in range(9):
        if i != 6:
            is_func[8][i] = True
            is_func[i][8] = True
    for i in range(8):
        is_func[8][size - 1 - i] = True
    for i in range(7):
        is_func[size - 1 - i][8] = True

    return grid, is_func


def _place_codewords(
    grid: List[List[int]], is_func: List[List[bool]], codewords: List[int]
) -> None:
    size = len(grid)
    bits: List[int] = []
    for cw in codewords:
        for shift in range(7, -1, -1):
            bits.append((cw >> shift) & 1)

    bit_idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for dc in (0, -1):
                c = col + dc
                if not is_func[row][c]:
                    grid[row][c] = bits[bit_idx] if bit_idx < len(bits) else 0
                    bit_idx += 1
        col -= 2
        upward = not upward


def _mask_condition(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _apply_format(grid: List[List[int]], mask: int) -> None:
    size = len(grid)
    fmt = _format_bits(mask)

    # Bit 14 (MSB) -> Bit 0 (LSB)
    def bit(idx: int) -> int:
        return (fmt >> idx) & 1

    # Top-left around finder
    coords_a = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    for i, (r, c) in enumerate(coords_a):
        grid[r][c] = bit(14 - i)

    # Bottom-left vertical + top-right horizontal
    for i in range(7):
        grid[size - 1 - i][8] = bit(14 - i)
    for i in range(8):
        grid[8][size - 8 + i] = bit(7 - i)


def _penalty_score(grid: List[List[int]]) -> int:
    size = len(grid)
    score = 0

    # Rule 1: 5+ same-color runs in rows & cols
    for line in grid:
        run_color, run_len = line[0], 1
        for cell in line[1:]:
            if cell == run_color:
                run_len += 1
            else:
                if run_len >= 5:
                    score += 3 + (run_len - 5)
                run_color, run_len = cell, 1
        if run_len >= 5:
            score += 3 + (run_len - 5)

    for c in range(size):
        run_color, run_len = grid[0][c], 1
        for r in range(1, size):
            cell = grid[r][c]
            if cell == run_color:
                run_len += 1
            else:
                if run_len >= 5:
                    score += 3 + (run_len - 5)
                run_color, run_len = cell, 1
        if run_len >= 5:
            score += 3 + (run_len - 5)

    # Rule 2: 2x2 solid blocks
    for r in range(size - 1):
        for c in range(size - 1):
            v = grid[r][c]
            if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                score += 3

    # Rule 3: finder-like patterns
    p1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0]
    p2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]
    for r in range(size):
        row = grid[r]
        for c in range(size - 10):
            seg = row[c : c + 11]
            if seg == p1 or seg == p2:
                score += 40
    for c in range(size):
        col = [grid[r][c] for r in range(size)]
        for r in range(size - 10):
            seg = col[r : r + 11]
            if seg == p1 or seg == p2:
                score += 40

    # Rule 4: balance of dark modules
    dark = sum(sum(row) for row in grid)
    total = size * size
    deviation = abs(dark * 20 - total * 10) // total
    score += deviation * 10
    return score


def make_qr_matrix(text: str) -> List[List[int]]:
    """Generate a QR code boolean/int (0=light, 1=dark) matrix for ``text``."""
    payload = text.encode("utf-8")
    version, codewords, align = _encode_data_codewords(payload)
    base_grid, is_func = _make_function_matrix(version, align)
    _place_codewords(base_grid, is_func, codewords)

    size = len(base_grid)
    best_grid: List[List[int]] = []
    best_score = 10**9

    for mask in range(8):
        cand = [row[:] for row in base_grid]
        for r in range(size):
            for c in range(size):
                if not is_func[r][c] and _mask_condition(mask, r, c):
                    cand[r][c] ^= 1
        _apply_format(cand, mask)
        sc = _penalty_score(cand)
        if sc < best_score:
            best_score = sc
            best_grid = cand

    return best_grid


def render_terminal_qr(text: str, border: int = 2, invert: bool = False) -> str:
    """Render a compact scannable QR code using Unicode half-block characters."""
    matrix = make_qr_matrix(text)
    size = len(matrix)
    full_w = size + border * 2
    padded = [[0] * full_w for _ in range(border)]
    for row in matrix:
        padded.append([0] * border + row + [0] * border)
    padded.extend([[0] * full_w for _ in range(border)])
    if len(padded) % 2 == 1:
        padded.append([0] * full_w)

    # By default assume dark terminal background -> invert so light modules use bright blocks
    # Wait: phone cameras scan white-on-black or black-on-white; using dark-on-light via
    # standard half-blocks works reliably when invert=True on dark terminals, or invert=False
    # on light terminals. Using standard white quiet zone with bright blocks on dark bg:
    lines: List[str] = []
    for r in range(0, len(padded), 2):
        top_row = padded[r]
        bot_row = padded[r + 1]
        chars: List[str] = []
        for t, b in zip(top_row, bot_row):
            if invert:
                t, b = 1 - t, 1 - b
            if t and b:
                chars.append("█")
            elif t and not b:
                chars.append("▀")
            elif not t and b:
                chars.append("▄")
            else:
                chars.append(" ")
        lines.append("".join(chars))
    return "\n".join(lines)


def render_svg_qr(text: str, border: int = 3, module_px: int = 6) -> str:
    """Render a crisp standalone SVG QR code (for desktop pairing page)."""
    matrix = make_qr_matrix(text)
    size = len(matrix)
    dim = (size + border * 2) * module_px
    rects: List[str] = []
    for r, row in enumerate(matrix):
        for c, val in enumerate(row):
            if val:
                x = (c + border) * module_px
                y = (r + border) * module_px
                rects.append(f'<rect x="{x}" y="{y}" width="{module_px}" height="{module_px}"/>')
    body = "".join(rects)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'width="{dim}" height="{dim}" shape-rendering="crispEdges">'
        f'<rect width="{dim}" height="{dim}" fill="#ffffff"/>'
        f'<g fill="#0f172a">{body}</g></svg>'
    )


def render_png_qr(text: str, border: int = 4, module_px: int = 10) -> bytes:
    """Render a crisp standalone grayscale PNG QR code using pure Python stdlib."""
    matrix = make_qr_matrix(text)
    size = len(matrix)
    dim = (size + border * 2) * module_px

    # Build raw PNG scanlines (filter byte 0 + grayscale pixels: 255=white, 15=near-black)
    rows = bytearray()
    white_row = bytes([0]) + bytes([255] * dim)
    for _ in range(border * module_px):
        rows.extend(white_row)

    left_pad = bytes([255] * (border * module_px))
    right_pad = left_pad
    dark_block = bytes([15] * module_px)
    light_block = bytes([255] * module_px)

    for r_vals in matrix:
        line = bytearray([0])
        line.extend(left_pad)
        for v in r_vals:
            line.extend(dark_block if v else light_block)
        line.extend(right_pad)
        line_bytes = bytes(line)
        for _ in range(module_px):
            rows.extend(line_bytes)

    for _ in range(border * module_px):
        rows.extend(white_row)

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack("!I", len(data)) + ctype + data + struct.pack("!I", crc)

    ihdr = struct.pack("!IIBBBBB", dim, dim, 8, 0, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", idat)
        + _chunk(b"IEND", b"")
    )

