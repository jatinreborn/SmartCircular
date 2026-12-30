from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ExtractionResult:
    text: str
    source_type: str
    page_count: int = 1
    warnings: list[str] = field(default_factory=list)
    # Retain word positions for local signature inspection only, never for AI.
    ocr_layouts: list = field(default_factory=list)


class DocumentProcessingError(Exception):
    pass


def extract_document(path: str, extension: str, tesseract_cmd: str = "") -> ExtractionResult:
    """Extract digital PDF text first and only use OCR when it is needed."""
    extension = extension.lower().lstrip(".")
    data_path = Path(path)
    if not data_path.exists() or data_path.stat().st_size == 0:
        raise DocumentProcessingError("The uploaded file is empty or unavailable.")
    if extension == "txt":
        text = data_path.read_text(encoding="utf-8", errors="replace").strip()
        if not text:
            raise DocumentProcessingError("The text file contains no readable content.")
        return ExtractionResult(text=text, source_type="plain_text")
    if extension == "pdf":
        return _extract_pdf(data_path, tesseract_cmd)
    if extension in {"png", "jpg", "jpeg"}:
        return _ocr_image(data_path, tesseract_cmd)
    raise DocumentProcessingError("This file type is not supported.")


def _extract_pdf(path: Path, tesseract_cmd: str) -> ExtractionResult:
    try:
        import fitz
        document = fitz.open(path)
    except Exception as exc:
        raise DocumentProcessingError("The PDF could not be opened. It may be malformed.") from exc
    try:
        text = "\n".join(page.get_text("text") for page in document).strip()
        page_count = len(document)
        if len(text.replace(" ", "")) >= 30:
            return ExtractionResult(text=text, source_type="digital_pdf", page_count=page_count)
        pages, layouts = [], []
        for page in document:
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            pages.append(_ocr_bytes(pix.tobytes("png"), tesseract_cmd, layouts))
            del pix
    except DocumentProcessingError as exc:
        raise DocumentProcessingError(
            "No meaningful embedded PDF text was found and OCR could not complete: " + str(exc)
        ) from exc
    finally:
        document.close()
    ocr_text = "\n".join(pages).strip()
    if not ocr_text:
        raise DocumentProcessingError("No readable text could be extracted from this scanned PDF.")
    return ExtractionResult(
        text=ocr_text, source_type="scanned_pdf", page_count=page_count,
        ocr_layouts=layouts,
        warnings=["Text was read with OCR; verify all extracted facts before publication."],
    )


def _ocr_image(path: Path, tesseract_cmd: str) -> ExtractionResult:
    layouts = []
    text = _ocr_bytes(path.read_bytes(), tesseract_cmd, layouts).strip()
    if not text:
        raise DocumentProcessingError("OCR completed but found no readable text in this image.")
    return ExtractionResult(
        text=text, source_type="image", ocr_layouts=layouts,
        warnings=["Text was read with OCR; verify all extracted facts before publication."],
    )


def _ocr_bytes(data: bytes, tesseract_cmd: str, layouts: list) -> str:
    try:
        import pytesseract
        from PIL import Image
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        with Image.open(io.BytesIO(data)) as image:
            if hasattr(pytesseract, "run_and_get_multiple_output"):
                try:
                    text, tsv = pytesseract.run_and_get_multiple_output(image, ["txt", "tsv"])
                    layouts.append((image.size, tsv))
                    return text
                except Exception:
                    # Optional layout failures must not prevent plain text OCR.
                    pass
            layouts.append(None)
            return pytesseract.image_to_string(image)
    except ImportError as exc:
        raise DocumentProcessingError("OCR dependencies are missing. Install Pillow and pytesseract.") from exc
    except pytesseract.TesseractNotFoundError as exc:
        raise DocumentProcessingError(
            "Tesseract is not installed or is not on PATH. See README for setup."
        ) from exc
    except Exception as exc:
        raise DocumentProcessingError("OCR could not read this image.") from exc
