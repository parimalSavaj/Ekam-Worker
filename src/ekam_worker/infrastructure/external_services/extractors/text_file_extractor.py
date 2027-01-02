"""Extract for text files (.txt, .md): bytes → clean text → pages of at most MAX_PAGE_CHARS characters.

The rules (PHASE-B-PLAN.md, piece W3):
- Encoding: follow a byte order mark (UTF-8, UTF-16 LE or BE, the formats the server accepts); without one,
  strict UTF-8. Bytes that are not valid text raise UnreadableTextError; no other encoding is guessed.
- Line endings \\r\\n and \\r become \\n, also when \\r and \\n arrive in different pieces.
- NUL characters are removed (PostgreSQL cannot store them); more than 1% NUL means it is not text.
- Other control characters are removed: U+0000-U+001F except tab, newline and form feed, U+007F-U+009F.
- A form feed (\\f) ends the page, as in documents that use it as a page break.
- A page is cut at MAX_PAGE_CHARS: at the last line break in its final CUT_WINDOW_CHARS characters,
  else at the last space there, else exactly at the limit.
- Pages that are blank after trimming are skipped; text is otherwise kept as it is (Markdown and any
  HTML tags stay in the text).
"""

import codecs
from collections.abc import Iterable, Iterator

from ekam_worker.infrastructure.external_services.extractors.extractor_types import (
    ExtractionStats,
    UnreadableTextError,
)

MAX_PAGE_CHARS = 100_000
CUT_WINDOW_CHARS = 1_000
# More NUL characters than this share of the text: a binary file with a text extension, not text.
MAX_NUL_SHARE = 0.01

_BOMS: tuple[tuple[bytes, str], ...] = (
    (codecs.BOM_UTF8, "utf-8"),
    (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"),
)
_CONTROL_CHARACTERS = [
    *(code for code in range(0x00, 0x20) if chr(code) not in "\t\n\f\r"),
    *range(0x7F, 0xA0),
]
_REMOVE_CONTROL = dict.fromkeys(_CONTROL_CHARACTERS)


class TextFileExtractor:
    def __init__(self, max_page_chars: int = MAX_PAGE_CHARS, cut_window_chars: int = CUT_WINDOW_CHARS) -> None:
        self._max_page_chars = max_page_chars
        self._cut_window_chars = min(cut_window_chars, max_page_chars)

    def pages(self, pieces: Iterable[bytes], stats: ExtractionStats) -> Iterator[str]:
        page = ""
        for text in self._clean_text(pieces, stats):
            *finished, rest = text.split("\f")
            for part in finished:
                # A form feed ends the page here, whatever its length.
                yield from self._keep(self._cut(page + part, stats, final=True), stats)
                page = ""
            page += rest
            if len(page) >= self._max_page_chars:
                *full, page = self._cut(page, stats, final=False)
                yield from self._keep(full, stats)
        yield from self._keep(self._cut(page, stats, final=True), stats)
        if stats.nul_characters_removed > stats.characters_read * MAX_NUL_SHARE:
            raise UnreadableTextError("The file does not look like text.")

    def _clean_text(self, pieces: Iterable[bytes], stats: ExtractionStats) -> Iterator[str]:
        """Decoded text with \\n line endings and without NUL or control characters, piece by piece."""
        iterator = iter(pieces)
        start = b""
        # Enough bytes to see the longest byte order mark (3), unless the file is shorter.
        for piece in iterator:
            start += piece
            if len(start) >= 3:
                break
        encoding, start = _encoding_of(start)
        decoder = codecs.getincrementaldecoder(encoding)(errors="strict")
        held_cr = False

        def decode(data: bytes, final: bool) -> str:
            try:
                return decoder.decode(data, final)
            except UnicodeDecodeError as error:
                raise UnreadableTextError(_not_text_message(encoding)) from error

        for data, final in _with_last(start, iterator):
            text = decode(data, final)
            if held_cr:
                text = "\r" + text
            # A \r at the end may be the first half of \r\n in the next piece: wait for it.
            held_cr = not final and text.endswith("\r")
            if held_cr:
                text = text[:-1]
            stats.characters_read += len(text)
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            nul_count = text.count("\x00")
            cleaned = text.translate(_REMOVE_CONTROL)
            stats.nul_characters_removed += nul_count
            stats.control_characters_removed += len(text) - len(cleaned) - nul_count
            if cleaned:
                yield cleaned

    def _cut(self, text: str, stats: ExtractionStats, final: bool) -> list[str]:
        """Pages of at most max_page_chars. Unless final, the last element is the unfinished rest."""
        parts: list[str] = []
        while len(text) > self._max_page_chars or (not final and len(text) == self._max_page_chars):
            window_start = self._max_page_chars - self._cut_window_chars
            window = text[window_start : self._max_page_chars]
            at = window.rfind("\n")
            if at < 0:
                at = window.rfind(" ")
            cut = window_start + at + 1 if at >= 0 else self._max_page_chars
            parts.append(text[:cut])
            text = text[cut:]
        parts.append(text)
        return parts

    @staticmethod
    def _keep(pages: list[str], stats: ExtractionStats) -> Iterator[str]:
        for page in pages:
            if page.strip():
                stats.characters_saved += len(page)
                yield page
            elif page:
                stats.blank_pages_skipped += 1


def _encoding_of(start: bytes) -> tuple[str, bytes]:
    for bom, encoding in _BOMS:
        if start.startswith(bom):
            return encoding, start[len(bom) :]
    return "utf-8", start


def _with_last(first: bytes, rest: Iterator[bytes]) -> Iterator[tuple[bytes, bool]]:
    """Yields (piece, is_last), starting with first, so the decoder knows when the file ends."""
    previous = first
    for piece in rest:
        yield previous, False
        previous = piece
    yield previous, True


def _not_text_message(encoding: str) -> str:
    if encoding == "utf-8":
        return "The file is not UTF-8 text."
    return "The file is not valid UTF-16 text."
