"""A source as the worker sees it: the columns it needs, nothing more."""

from dataclasses import dataclass

from ekam_worker.domain.enums.source_stage import SourceStage
from ekam_worker.domain.enums.source_status import SourceStatus
from ekam_worker.domain.enums.source_type import SourceType


@dataclass(frozen=True)
class SourceEntity:
    id: str
    knowledge_base_id: str
    type: SourceType
    name: str
    status: SourceStatus
    # The stage running now, or the one that failed. None while stored or ready.
    stage: SourceStage | None
    # Files only (pdf, text_file): where the server stored the file. None for web pages.
    storage_key: str | None

    def waits_for(self, stage: SourceStage) -> bool:
        """Whether this stage still has to run. False for repeated and late messages.
        A source processing at this stage still waits for it: the worker that started it may have crashed."""
        if self.status is SourceStatus.STORED:
            return stage is SourceStage.EXTRACT
        return self.status is SourceStatus.PROCESSING and self.stage is stage
