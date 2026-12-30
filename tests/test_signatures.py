from io import BytesIO
from pathlib import Path
from shutil import which

import pymupdf
import pytest
from PIL import Image, ImageDraw

from app.services.document_processor import extract_document
from app.services.signatures import ABSENT, LIKELY, UNCLEAR, detect_signature


INK = [(330, 670), (356, 632), (362, 671), (390, 640),
       (382, 672), (417, 646), (432, 666), (465, 650)]


@pytest.mark.parametrize("title", ["Principal", "H.O.D.", "Head of Department", "Registrar",
                                   "Dean", "Coordinator", "Authorised Signatory"])
def test_ink_on_middle_page(tmp_path, title):
    path = tmp_path / "notice.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 70), "A research workshop for computer science students.")
        page = pdf.new_page(width=600, height=800)
        page.insert_text((380, 700), title, fontsize=12)
        page.draw_polyline(INK, color=(0, 0, .6), width=2)
        pdf.new_page().insert_text((40, 70), "Appendix")
        pdf.save(path)
    result = detect_signature(path, extract_document(path, "pdf"))
    assert result.result == LIKELY and result.authority == title.rstrip(".")
    assert "Page 2" in result.evidence
    with Image.open(BytesIO(result.preview)) as crop:
        assert crop.width <= 420 and crop.height <= 180


@pytest.mark.parametrize("decoration", ["none", "title", "printed", "field", "ambiguous"])
def test_unsigned_and_unclear(tmp_path, decoration):
    path = tmp_path / "notice.pdf"
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=600, height=800)
        page.insert_text((40, 70), "A research workshop for computer science students.")
        if decoration != "none":
            page.insert_text((380, 700), "Principal")
        if decoration == "printed":
            page.draw_rect((10, 10, 590, 790))
            page.draw_circle((320, 640), 27)
            page.draw_circle((320, 640), 24)
            page.insert_text((305, 644), "SEAL")
            page.insert_text((370, 650), "Office of the Principal")
            page.draw_line((370, 660), (520, 660))
        if decoration == "field":
            widget = pymupdf.Widget()
            widget.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
            widget.field_name = "approval"
            widget.rect = pymupdf.Rect(345, 620, 505, 680)
            page.add_widget(widget)
        if decoration == "ambiguous":
            page.draw_polyline([(335, 670), (400, 636), (465, 670)], width=2)
        pdf.save(path)
    result = detect_signature(path, extract_document(path, "pdf"))
    assert result.result == (UNCLEAR if decoration == "ambiguous" else ABSENT)
    if decoration == "field":
        assert "0 populated, 1 empty" in result.evidence


def test_populated_field_without_visible_ink(tmp_path, monkeypatch):
    from types import SimpleNamespace
    path = tmp_path / "notice.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 70), "A research workshop for computer science students.")
        pdf.save(path)
    # Simulate only the PDF reader's field occupancy flag.
    monkeypatch.setattr(pymupdf.Page, "widgets", lambda page, types: [SimpleNamespace(is_signed=True)])
    result = detect_signature(path, extract_document(path, "pdf"))
    assert result.result == UNCLEAR and "1 populated, 0 empty" in result.evidence


def test_skips_unreadable_page_and_keeps_checking(tmp_path, monkeypatch):
    from app.services import signatures
    path = tmp_path / "notice.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 70), "A research workshop for computer science students.")
        page = pdf.new_page()
        page.insert_text((380, 700), "Dean")
        page.draw_polyline(INK, width=2)
        pdf.save(path)
    inspect = signatures._pdf_page

    def inspect_second(page, layout, command):
        if page.number == 0:
            raise RuntimeError("Page could not render")
        return inspect(page, layout, command)

    monkeypatch.setattr(signatures, "_pdf_page", inspect_second)
    result = detect_signature(path, extract_document(path, "pdf"))
    assert result.result == LIKELY and "Page 2" in result.evidence and "unreadable" in result.evidence


@pytest.mark.parametrize("extension, signed", [("png", True), ("pdf", True), ("png", False)])
def test_scanned_ink_with_local_ocr(tmp_path, monkeypatch, extension, signed):
    import pytesseract
    command = which("tesseract") or r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if not Path(command).exists():
        pytest.skip("Requires local Tesseract")
    monkeypatch.setattr(pytesseract.pytesseract, "tesseract_cmd", command)
    path = tmp_path / ("scan." + extension)
    image = Image.new("RGB", (600, 800), "white")
    draw = ImageDraw.Draw(image)
    draw.text((35, 50), "All students are invited to the workshop.", fill="black", font_size=22)
    draw.text((370, 700), "Principal", fill="black", font_size=24)
    if signed:
        draw.line(INK, fill="navy", width=3)
    image.save(path)
    extraction = extract_document(path, extension, command)
    assert "Principal" in extraction.text
    result = detect_signature(path, extraction, command)
    assert result.authority == "Principal" and result.result == (LIKELY if signed else ABSENT)
