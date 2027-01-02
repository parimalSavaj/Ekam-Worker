"""The text file extractor's rules, one test each. Pure: no containers. Small page sizes make the cuts visible."""

import codecs
import time
import tracemalloc
from collections.abc import Iterable, Iterator

import pytest

from ekam_worker.infrastructure.external_services.extractors.extractor_types import (
    ExtractionStats,
    UnreadableTextError,
)
from ekam_worker.infrastructure.external_services.extractors.text_file_extractor import TextFileExtractor


def extract(data: bytes | Iterable[bytes], max_page_chars: int = 100_000, cut_window_chars: int = 1_000) -> list[str]:
    pieces = [data] if isinstance(data, bytes) else data
    return list(TextFileExtractor(max_page_chars, cut_window_chars).pages(pieces, ExtractionStats()))


def one_byte_at_a_time(data: bytes) -> list[bytes]:
    return [data[index : index + 1] for index in range(len(data))]


# Encoding


def test_reads_utf8() -> None:
    assert extract("Grüße, नमस्ते, 你好 🙂\n".encode()) == ["Grüße, नमस्ते, 你好 🙂\n"]


def test_removes_a_utf8_byte_order_mark() -> None:
    assert extract(codecs.BOM_UTF8 + b"hello") == ["hello"]


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_reads_utf16_with_its_byte_order_mark(encoding: str) -> None:
    bom = codecs.BOM_UTF16_LE if encoding == "utf-16-le" else codecs.BOM_UTF16_BE
    assert extract(bom + "héllo 🙂".encode(encoding)) == ["héllo 🙂"]


def test_a_character_split_across_pieces_is_read_whole() -> None:
    data = "ab🙂cd é".encode()
    assert extract(one_byte_at_a_time(data)) == ["ab🙂cd é"]


def test_a_byte_order_mark_split_across_pieces_is_recognised() -> None:
    data = codecs.BOM_UTF16_LE + "hi".encode("utf-16-le")
    assert extract(one_byte_at_a_time(data)) == ["hi"]


def test_refuses_bytes_that_are_not_utf8() -> None:
    # "café" saved as Windows-1252: é is the single byte 0xE9.
    with pytest.raises(UnreadableTextError, match="not UTF-8 text"):
        extract(b"caf\xe9")


def test_refuses_a_utf8_sequence_cut_off_at_the_end_of_the_file() -> None:
    with pytest.raises(UnreadableTextError, match="not UTF-8 text"):
        extract("é".encode()[:1])


def test_refuses_broken_utf16() -> None:
    with pytest.raises(UnreadableTextError, match="not valid UTF-16 text"):
        extract(codecs.BOM_UTF16_LE + "hi".encode("utf-16-le") + b"\x00")


# Line endings and characters


def test_turns_every_line_ending_into_a_newline() -> None:
    assert extract(b"a\r\nb\rc\nd") == ["a\nb\nc\nd"]


def test_a_crlf_split_across_pieces_is_one_newline() -> None:
    assert extract([b"a\r", b"\nb"]) == ["a\nb"]


def test_a_carriage_return_at_the_very_end_is_a_newline() -> None:
    assert extract([b"a", b"\r"]) == ["a\n"]


def test_removes_a_few_nul_characters_and_counts_them() -> None:
    stats = ExtractionStats()
    pages = list(TextFileExtractor().pages([b"a" * 200 + b"\x00b"], stats))

    assert pages == ["a" * 200 + "b"]
    assert stats.nul_characters_removed == 1


def test_refuses_a_file_that_is_mostly_nul_characters() -> None:
    with pytest.raises(UnreadableTextError, match="does not look like text"):
        extract(b"ab\x00\x00cd")


def test_removes_control_characters_but_keeps_tabs_and_newlines() -> None:
    stats = ExtractionStats()
    pages = list(TextFileExtractor().pages(["a\tb\x07c\x1bd\x0be\x7ff\x85g\nh".encode()], stats))

    assert pages == ["a\tbcdefg\nh"]
    assert stats.control_characters_removed == 5


def test_counts_the_characters_saved_not_the_characters_read() -> None:
    # A Windows file: byte order mark, \r\n line endings, a control character and a blank page.
    stats = ExtractionStats()
    data = codecs.BOM_UTF8 + b"line one\r\nline\x07 two\r\n\f \r\n\fpage three\r\n"
    pages = list(TextFileExtractor().pages([data], stats))

    assert pages == ["line one\nline two\n", "page three\n"]
    assert stats.characters_saved == sum(len(page) for page in pages) == 29
    assert stats.characters_read == 38


# Pages


def test_a_form_feed_starts_a_new_page() -> None:
    assert extract(b"page one\fpage two\f\fpage three") == ["page one", "page two", "page three"]


def test_cuts_a_long_page_at_the_last_line_break_near_the_limit() -> None:
    text = "aaaa bbbb\ncccc dddd\neeee"
    assert extract(text.encode(), max_page_chars=12, cut_window_chars=6) == ["aaaa bbbb\n", "cccc dddd\n", "eeee"]


def test_cuts_at_the_last_space_when_there_is_no_line_break_near_the_limit() -> None:
    assert extract(b"aaaa bbbb cccc", max_page_chars=12, cut_window_chars=6) == ["aaaa bbbb ", "cccc"]


def test_cuts_exactly_at_the_limit_when_there_is_no_break_at_all() -> None:
    assert extract(b"a" * 25, max_page_chars=10, cut_window_chars=3) == ["a" * 10, "a" * 10, "a" * 5]


def test_no_page_is_longer_than_the_limit() -> None:
    text = ("word " * 7 + "\n") * 500
    pages = extract(text.encode(), max_page_chars=100, cut_window_chars=20)

    assert all(len(page) <= 100 for page in pages)
    assert "".join(pages) == text


def test_cuts_the_same_way_whatever_the_piece_sizes() -> None:
    data = (("line " * 9 + "\n") * 40).encode()
    whole = extract(data, max_page_chars=70, cut_window_chars=15)

    assert extract(one_byte_at_a_time(data), max_page_chars=70, cut_window_chars=15) == whole


def test_skips_blank_pages() -> None:
    stats = ExtractionStats()
    pages = list(TextFileExtractor().pages([b"one\f \n\t\ftwo"], stats))

    assert pages == ["one", "two"]
    assert stats.blank_pages_skipped == 1


def test_keeps_markdown_and_html_as_they_are() -> None:
    text = "# Title\n\n- **bold** <b>tag</b>\n"
    assert extract(text.encode()) == [text]


# Empty files


@pytest.mark.parametrize("data", [b"", codecs.BOM_UTF8, b" \n\r\n\t "])
def test_an_empty_file_has_no_pages(data: bytes) -> None:
    assert extract(data) == []


def test_no_pieces_at_all_has_no_pages() -> None:
    assert extract([]) == []


# Big files


def generated_text(total_bytes: int, piece_bytes: int = 1024 * 1024) -> Iterator[bytes]:
    """Text made on the fly, piece by piece, like a download: never held whole anywhere."""
    line = ("The quick brown fox jumps over the lazy dog. " * 3 + "\n").encode()
    piece = line * (piece_bytes // len(line))
    for _ in range(total_bytes // len(piece)):
        yield piece


def test_a_200_mb_file_is_read_with_little_memory() -> None:
    stats = ExtractionStats()
    page_count = 0
    tracemalloc.start()
    started = time.monotonic()
    try:
        for page in TextFileExtractor().pages(generated_text(200 * 1024 * 1024), stats):
            assert len(page) <= 100_000
            page_count += 1
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert stats.characters_read >= 199 * 1024 * 1024
    assert page_count > 2_000
    assert peak < 20 * 1024 * 1024, f"peak memory {peak / 1024 / 1024:.1f} MB"
    assert time.monotonic() - started < 60
