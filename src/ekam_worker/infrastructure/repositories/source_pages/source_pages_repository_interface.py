"""What the extract stage needs from the source_pages table."""

from collections.abc import Iterable
from typing import Protocol


class ISourcePagesRepository(Protocol):
    def replace_pages(self, source_id: str, pages: Iterable[str]) -> int | None:
        """Saves the pages as pages 1, 2, 3 … of the source, replacing any saved before, and returns how many
        there are. Reads the pages lazily and saves them in small batches, so a big file never sits in
        memory. None when the source was deleted meanwhile: saving stops there."""
        ...
