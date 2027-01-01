"""What the use cases need from the sources table. Tests and later pieces depend on this, not on SQL."""

from typing import Protocol

from ekam_worker.domain.entities.source import SourceEntity


class ISourcesRepository(Protocol):
    def find_by_id(self, source_id: str) -> SourceEntity | None:
        """None when no source has this id, for example because it was deleted after the upload."""
        ...
