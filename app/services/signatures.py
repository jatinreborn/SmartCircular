"""Local, advisory checks for visible ink and PDF form field occupancy."""
import io
import re
from dataclasses import dataclass

import pymupdf
from PIL import Image, ImageDraw, ImageOps


AUTHORITY = re.compile(
    r"\b(?:principal|h\.?\s*o\.?\s*d|head of (?:the )?department|registrar|dean|"
    r"co-?ordinator|authori[sz]ed signatory)\b", re.I)
LIKELY = "Signature likely present"
UNCLEAR = "Signature unclear"
ABSENT = "No signature detected"
MANUAL = "Manual review required"


@dataclass
class Finding:
    result: str
    evidence: str
    authority: str | None = None
    preview: bytes | None = None


def _ocr_words(layout, image):
    (width, height), tsv = layout
    for row in tsv.splitlines()[1:]:
        fields = row.split("\t", 11)
        if len(fields) != 12 or fields[0] != "5" or not fields[11].strip():
            continue
        left, top, w, h = map(int, fields[6:10])
        box = (left * image.width // width, top * image.height // height,
               (left + w) * image.width // width, (top + h) * image.height // height)
        yield box, fields[11], float(fields[10]) >= 70


def _anchors(words):
    for i, (box, text, _) in enumerate(words):
        phrase = text
        for other, token, _ in words[i+1:i+4]:
            if abs(other[1] - box[1]) > max(5, box[3] - box[1]):
                break
            phrase += " " + token
        match = AUTHORITY.match(phrase.strip(" ([:"))
        if match:
            yield box, match.group()[:60]


def _strokes(region, unit):
    """Score connected, thin, irregular strokes. Ignore isolated glyphs and rules."""
    mask = region.point(lambda p: 255 if p < 175 else 0)
    if mask.histogram()[255] > region.width * region.height * .22:
        return 1  # Dense or dark area cannot be resolved safely.
    padded = ImageOps.expand(mask, 1)
    width = padded.width
    pixels = bytearray(padded.tobytes())
    offsets = (-width-1, -width, -width+1, -1, 1, width-1, width, width+1)
    score = 0
    start = pixels.find(255)
    while start >= 0:
        pixels[start] = 0
        stack = [start]
        columns = {}
        top = bottom = start // width
        count = 0
        while stack:
            pos = stack.pop()
            y, x = divmod(pos, width)
            top, bottom = min(top, y), max(bottom, y)
            columns[x] = min(y, columns.get(x, y))
            count += 1
            for step in offsets:
                neighbor = pos + step
                if pixels[neighbor]:
                    pixels[neighbor] = 0
                    stack.append(neighbor)
        start = pixels.find(255, start + 1)
        w, h = len(columns), bottom - top + 1
        if w < 2.5 * unit or h < .8 * unit or not 1.5 < w / h < 10:
            continue
        if not .025 < count / (w * h) < .35:
            continue
        # Count substantial changes of direction along the upper ink contour.
        turns = direction = 0
        peak = columns[min(columns)]
        for x in sorted(columns):
            delta = columns[x] - peak
            if abs(delta) < max(3, h * .19):
                continue
            if direction * delta < 0:
                turns += 1
            direction, peak = delta, columns[x]
        if turns >= 3 and w >= 3 * unit and h >= 1.15 * unit:
            return 2
        if turns >= 1:
            score = 1
    return score


def _inspect_page(image, words, page_number):
    clean = image.copy()
    pen = ImageDraw.Draw(clean)
    for box, _, confident in words:
        if confident:
            pen.rectangle(box, fill=255)
    anchors = list(_anchors(words))
    if not anchors:
        # A footer mark without a recognizable title warrants a closer look.
        anchors = [((0, int(image.height * .75), image.width, image.height), None)]
    best = None
    for (left, top, right, bottom), title in anchors:
        unit = max(8, image.width / 65, min(bottom - top, image.width / 32))
        bounds = (max(0, int(left - 7 * unit)), max(0, int(top - 6 * unit)),
                  min(image.width, int(right + 9 * unit)), min(image.height, int(bottom + 3 * unit)))
        score = _strokes(clean.crop(bounds), unit)
        if score and not title:
            score = 1
        if best is None or score > best[0]:
            best = score, title, bounds
        if score == 2:
            break
    score, title, bounds = best
    evidence = ("No distinct handwriting-like strokes found.",
                "Ambiguous ink marks. Inspect the original.",
                "Connected ink strokes with several changes of direction near the designation.")[score]
    preview = None
    if score or title:
        crop = image.crop(bounds)
        crop.thumbnail((420, 180))
        buffer = io.BytesIO()
        crop.save(buffer, format="JPEG", quality=82)
        preview = buffer.getvalue()
    return Finding((ABSENT, UNCLEAR, LIKELY)[score], f"Page {page_number}. {evidence}", title, preview)


def _scan_words(image, command):
    # Older OCR builds and image-only pages in mixed PDFs may lack a layout.
    import pytesseract
    if command:
        pytesseract.pytesseract.tesseract_cmd = command
    tsv = pytesseract.image_to_data(image, timeout=4)
    return list(_ocr_words((image.size, tsv), image))


def _pdf_page(page, layout, command):
    zoom = min(960 / page.rect.width, 1400 / page.rect.height)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY, alpha=False)
    image = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    if layout:
        words = list(_ocr_words(layout, image))
    else:
        words = []
        for word in page.get_text("words", sort=True):
            rect = pymupdf.Rect(word[:4]) * page.rotation_matrix * pymupdf.Matrix(zoom, zoom)
            words.append((tuple(rect.irect), word[4], True))
        if not words and page.get_images():
            words = _scan_words(image, command)
    return _inspect_page(image, words, page.number + 1)


def _pdf(path, layouts, command):
    rank = {ABSENT: 0, UNCLEAR: 1, LIKELY: 2}
    best = None
    inspected = failed = empty = populated = 0
    with pymupdf.open(path) as document:
        for page in document:
            for widget in page.widgets(types=[pymupdf.PDF_WIDGET_TYPE_SIGNATURE]):
                if widget.is_signed:
                    populated += 1
                else:
                    empty += 1
            try:
                layout = layouts[page.number] if layouts else None
                finding = _pdf_page(page, layout, command)
            except Exception:
                failed += 1
                continue
            inspected += 1
            if best is None or (rank[finding.result], bool(finding.authority)) > (rank[best.result], bool(best.authority)):
                best = finding
    if best is None:
        best = Finding(MANUAL, "Inspect the original document.")
    best.evidence += f" Pages inspected: {inspected}."
    if failed:
        best.evidence += f" Check {failed} unreadable page(s) manually."
        if best.result == ABSENT:
            best.result = MANUAL
    if empty or populated:
        best.evidence += f" PDF signature fields: {populated} populated, {empty} empty."
    if populated and best.result == ABSENT:
        best.result = UNCLEAR
    return best


def detect_signature(path, extraction, command=""):
    try:
        if extraction.source_type in {"digital_pdf", "scanned_pdf"}:
            return _pdf(path, extraction.ocr_layouts, command)
        if extraction.source_type == "image":
            with Image.open(path) as source:
                source.thumbnail((960, 1400))
                image = source.convert("L")
            layout = extraction.ocr_layouts[0] if extraction.ocr_layouts else None
            words = list(_ocr_words(layout, image)) if layout else _scan_words(image, command)
            return _inspect_page(image, words, 1)
        return Finding(MANUAL, "No visual layout available. Inspect the original.")
    except Exception:
        # An optional visual check must never invalidate a readable circular.
        return Finding(MANUAL, "Automatic inspection could not finish. Check the original.")
