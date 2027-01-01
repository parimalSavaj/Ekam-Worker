"""What the use cases need from the sources table. Tests and later pieces depend on this, not on SQL."""

from typing import Protocol

from ekam_worker.domain.entities.source import SourceEntity
from ekam_worker.domain.enums.source_stage import SourceStage


class ISourcesRepository(Protocol):
    def find_by_id(self, source_id: str) -> SourceEntity | None:
        """None when no source has this id, for example because it was deleted after the upload."""
        ...

    def start_stage(self, source_id: str, stage: SourceStage) -> bool:
        """Marks the source processing at this stage. False when it no longer waits for this stage
        (another worker moved it on, it failed, or it was deleted)."""
        ...

    def mark_ready(self, source_id: str, stage: SourceStage) -> bool:
        """Marks a source processing at this stage ready. False when it is no longer processing at this stage.
        Piece W2 only: from W3 on, a stage moves the source to the next stage instead."""
        ...
