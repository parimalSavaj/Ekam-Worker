"""Turns a text file's bytes into pages. The stage depends on this, so the rules can change or a test can
use a fake."""

from collections.abc import Iterable, Iterator
from typing import Protocol

from ekam_worker.infrastructure.external_services.extractors.extractor_types import ExtractionStats


class ITextFileExtractor(Protocol):
    def pages(self, pieces: Iterable[bytes], stats: ExtractionStats) -> Iterator[str]:
        """The pages in order, read piece by piece so memory stays small whatever the file size. Blank
        pages are left out. Raises UnreadableTextError when the bytes are not text; pages before that
        point may already have been yielded."""
        ...
