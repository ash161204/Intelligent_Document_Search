"""Read text (with sizes) and page pictures out of PDFs.

PDFium is not thread-safe, so every call into it goes through one lock.
"""

from __future__ import annotations

import ctypes
import io
import statistics
import threading

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from app.errors import InvalidUpload
from app.search.chunking import Line

_lock = threading.Lock()
IMAGE_WIDTH = 1200


def _open(data: bytes) -> pdfium.PdfDocument:
    try:
        return pdfium.PdfDocument(data)
    except pdfium.PdfiumError as e:
        if "password" in str(e).lower():
            raise InvalidUpload("This PDF is password-protected. Please upload an unlocked copy.") from e
        raise InvalidUpload("This file can't be read as a PDF. It may be damaged.") from e


def inspect(data: bytes) -> tuple[int, str]:
    """(number of pages, title from the file's own details, which is often empty)"""
    with _lock:
        doc = _open(data)
        try:
            return len(doc), clean(doc.get_metadata_dict().get("Title", ""))
        finally:
            doc.close()


def clean(text: str) -> str:
    text = text.encode("utf-16", "surrogatepass").decode("utf-16", "ignore")
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def _page_lines(page: pdfium.PdfPage) -> list[Line]:
    textpage = page.get_textpage()
    try:
        lines: list[Line] = []
        chars: list[str] = []
        heights: list[float] = []
        box = raw.FS_RECTF()

        def finish() -> None:
            text = clean("".join(chars))
            if text and heights:
                lines.append(Line(text, round(statistics.median(heights), 1)))
            chars.clear()
            heights.clear()

        for i in range(textpage.count_chars()):
            code = raw.FPDFText_GetUnicode(textpage, i)
            if code in (10, 13):
                finish()
            elif code in (2, 0xFFFE):  # PDFium's marker for a word hyphenated across two lines
                chars.append("-")
            else:
                chars.append(chr(code))
                if code > 32 and raw.FPDFText_GetLooseCharBox(textpage, i, ctypes.byref(box)):
                    heights.append(abs(box.top - box.bottom))
        finish()
        return lines
    finally:
        textpage.close()


def read_pages(data: bytes) -> list[tuple[int, list[Line]]]:
    """[(page number starting at 1, its lines), ...]. The lock is released between pages so page views stay fast."""
    with _lock:
        doc = _open(data)
        count = len(doc)
    try:
        pages = []
        for i in range(count):
            with _lock:
                page = doc[i]
                try:
                    pages.append((i + 1, _page_lines(page)))
                finally:
                    page.close()
        return pages
    finally:
        with _lock:
            doc.close()


def page_image(data: bytes, number: int, kind: str = "WEBP", width: int = IMAGE_WIDTH) -> bytes:
    """One page as a picture."""
    with _lock:
        doc = _open(data)
        try:
            page = doc[number - 1]
            try:
                scale = min(width / max(page.get_width(), 1), 2 * width / max(page.get_height(), 1))
                image = page.render(scale=scale).to_pil().convert("RGB")
            finally:
                page.close()
        finally:
            doc.close()
    out = io.BytesIO()
    image.save(out, kind, quality=82)
    return out.getvalue()
