"""Split a manual into searchable passages.

Input is the printed lines of each page with their text size, so the same code handles uploaded PDFs
and the PM209 benchmark. A line printed clearly larger than the body text is treated as a heading.
Each passage stays on one page (answers must point to an exact page) and remembers its heading,
including one carried over from the page before.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass

HEADING_RATIO = 1.15  # heading = at least this much larger than the manual's body text
MAX_HEADING_WORDS = 14
_LETTERS = re.compile(r"[^\W\d_]{2,}")


@dataclass(frozen=True)
class Line:
    text: str
    size: float


@dataclass(frozen=True)
class Chunk:
    page: int
    heading: str
    text: str

    @property
    def search_text(self) -> str:
        """What gets indexed: the passage together with the section it belongs to."""
        return f"{self.heading}\n{self.text}" if self.heading else self.text


def body_size(pages: list[tuple[int, list[Line]]]) -> float:
    """The size most of the text is printed in (each line counts once per word)."""
    sizes = [line.size for _, lines in pages for line in lines for _ in line.text.split()]
    return statistics.median(sizes) if sizes else 0.0


def is_heading(line: Line, body: float) -> bool:
    return (
        body > 0
        and line.size >= body * HEADING_RATIO
        and len(line.text.split()) <= MAX_HEADING_WORDS
        and _LETTERS.search(line.text) is not None
    )


def _without_page_number(lines: list[Line]) -> list[Line]:
    """Drop a bare number printed first or last on the page."""
    start = 1 if lines and lines[0].text.isdigit() else 0
    end = len(lines) - 1 if len(lines) > start and lines[-1].text.isdigit() else len(lines)
    return lines[start:end]


def build_chunks(pages: list[tuple[int, list[Line]]], max_words: int = 80, overlap_words: int = 20) -> list[Chunk]:
    body = body_size(pages)
    chunks: list[Chunk] = []
    heading = ""
    for number, lines in pages:
        section: list[str] = []
        previous_was_heading = False
        heading_unused = False  # a heading on this page that no passage carries yet
        lines = _without_page_number(lines)

        def flush() -> None:
            nonlocal heading_unused
            words = " ".join(section).split()
            if not _LETTERS.search(" ".join(section)):  # nothing, or only numbers from a drawing
                words = []
                if heading_unused:  # a heading with no text below it must still be findable
                    chunks.append(Chunk(number, "", heading))
            heading_unused = False
            start = 0
            while start < len(words):
                chunks.append(Chunk(number, heading, " ".join(words[start : start + max_words])))
                if start + max_words >= len(words):
                    break
                start += max_words - overlap_words
            section.clear()

        for line in lines:
            if is_heading(line, body):
                if previous_was_heading:  # a heading printed over two lines, or a title and its subtitle
                    heading = f"{heading} {line.text}" if len(heading.split()) < MAX_HEADING_WORDS else line.text
                else:
                    flush()
                    heading = line.text
                previous_was_heading = heading_unused = True
            else:
                section.append(line.text)
                previous_was_heading = False
        flush()
    return chunks
