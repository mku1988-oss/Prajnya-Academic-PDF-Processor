"""
A figure whose colour profile lacks its channel count (`/N`): PDFium draws
nothing there; the backend puts the PDF's own JPEG in
(eval/blank_images/GATE.md).
"""
import io

import pytest
from PIL import Image

from src.processing.pdf import get_backend


def _jpeg() -> bytes:
    """A red picture, 40 x 20 pixels."""
    stream = io.BytesIO()
    Image.new("RGB", (40, 20), (200, 30, 30)).save(stream, "JPEG")
    return stream.getvalue()


def _pdf(path, colour_space: bytes, matrix: bytes = b"100 0 0 50 50 100", text_rule: bytes = b""):
    """A 200 x 200 point page with one JPEG at `matrix`."""
    jpeg, content = _jpeg(), b"q " + matrix + b" cm /Im0 Do Q " + text_rule
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R "
        b"/Resources << /XObject << /Im0 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
        b"<< /Type /XObject /Subtype /Image /Width 40 /Height 20 /BitsPerComponent 8 "
        b"/ColorSpace %s /Filter /DCTDecode /Length %d >>\nstream\n%s\nendstream"
        % (colour_space, len(jpeg), jpeg),
        b"<< /Alternate /DeviceRGB /Length 4 >>\nstream\nabcd\nendstream",     # no /N
    ]
    data, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(data))
        data += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = len(data)
    data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    data += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    data += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, table)
    path.write_bytes(data)
    return path


def _render(path) -> Image.Image:
    with get_backend("pypdfium2").open(path) as document:
        return document.page(0).render(dpi=72)


def _is_red(pixel) -> bool:
    return pixel[0] > 150 and pixel[1] < 80 and pixel[2] < 80


BROKEN = b"[/ICCBased 6 0 R]"


def test_the_undrawn_figure_is_put_in_its_place(tmp_path):
    page = _render(_pdf(tmp_path / "a.pdf", BROKEN))
    assert _is_red(page.getpixel((100, 75)))           # the figure: x 50-150, y 50-100 from the top
    assert page.getpixel((100, 45)) == page.getpixel((45, 75)) == (255, 255, 255)
    assert page.getpixel((100, 105)) == page.getpixel((155, 75)) == (255, 255, 255)


def test_it_matches_what_a_healthy_pdf_shows(tmp_path):
    broken = _render(_pdf(tmp_path / "a.pdf", BROKEN))
    healthy = _render(_pdf(tmp_path / "b.pdf", b"/DeviceRGB"))
    assert _is_red(healthy.getpixel((100, 75)))
    assert all(abs(x - y) <= 3 for x, y in zip(broken.getpixel((100, 75)), healthy.getpixel((100, 75))))


def test_ink_printed_over_the_figure_stays(tmp_path):
    page = _render(_pdf(tmp_path / "a.pdf", BROKEN, text_rule=b"0 0 0 rg 90 115 20 20 re f"))
    assert page.getpixel((100, 75)) == (0, 0, 0)


@pytest.mark.parametrize("matrix", [b"0 100 -50 0 150 50", b"100 0 0 -50 50 150"])
def test_a_turned_or_flipped_figure_is_left_as_before(tmp_path, matrix):
    page = _render(_pdf(tmp_path / "a.pdf", BROKEN, matrix=matrix))
    assert page.getcolors() == [(200 * 200, (255, 255, 255))]


def test_a_figure_reaching_past_the_page_edge(tmp_path):
    page = _render(_pdf(tmp_path / "a.pdf", BROKEN, matrix=b"100 0 0 50 150 100"))
    assert page.size == (200, 200) and _is_red(page.getpixel((190, 75)))
