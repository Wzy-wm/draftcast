"""Tests for DraftCast's pure-Python ISO/IEC 18004 QR encoder."""

from draftcast.qr import make_qr_matrix, render_png_qr, render_svg_qr, render_terminal_qr


def _has_finder_at(mat, top, left):
    expected = [
        [1, 1, 1, 1, 1, 1, 1],
        [1, 0, 0, 0, 0, 0, 1],
        [1, 0, 1, 1, 1, 0, 1],
        [1, 0, 1, 1, 1, 0, 1],
        [1, 0, 1, 1, 1, 0, 1],
        [1, 0, 0, 0, 0, 0, 1],
        [1, 1, 1, 1, 1, 1, 1],
    ]
    for r in range(7):
        for c in range(7):
            if mat[top + r][left + c] != expected[r][c]:
                return False
    return True


def test_qr_versions_and_finders():
    # Short URL -> V1 (21x21) or V2 (25x25)
    m_short = make_qr_matrix("http://10.0.0.2:8765/")
    assert len(m_short) == len(m_short[0])
    assert len(m_short) in (21, 25)
    n = len(m_short)
    assert _has_finder_at(m_short, 0, 0)
    assert _has_finder_at(m_short, 0, n - 7)
    assert _has_finder_at(m_short, n - 7, 0)

    # Longer URL with pairing token -> V3/V4
    m_long = make_qr_matrix("http://192.168.100.245:8765/?token=AbCdEf1234567890")
    n2 = len(m_long)
    assert n2 in (29, 33)
    assert _has_finder_at(m_long, 0, 0)
    assert _has_finder_at(m_long, 0, n2 - 7)
    assert _has_finder_at(m_long, n2 - 7, 0)


def test_qr_renderers():
    url = "http://192.168.1.42:8765/"
    term = render_terminal_qr(url)
    assert len(term.splitlines()) >= 12
    assert any(ch in term for ch in ("█", "▀", "▄"))

    svg = render_svg_qr(url)
    assert svg.startswith("<svg ")
    assert "</svg>" in svg
    assert "<rect " in svg

    png = render_png_qr(url)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png) > 150


def test_png_roundtrip_all_versions():
    """Use a decoder independent of the implementation, including two-block V6."""
    from io import BytesIO

    import pytest

    zxingcpp = pytest.importorskip("zxingcpp")
    image = pytest.importorskip("PIL.Image")
    samples = [
        "short",
        "http://192.168.1.42:8765/",
        "http://192.168.1.42:8765/?pair=abc12345",
        "http://192.168.1.42:8765/?pair=" + "x" * 24,
        "y" * 106,
        "z" * 134,
    ]
    for version, value in enumerate(samples, 1):
        with image.open(BytesIO(render_png_qr(value))) as png:
            assert png.width == (17 + 4 * version + 8) * 10
            assert zxingcpp.read_barcode(png).text == value
