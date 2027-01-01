"""The input of the process-source use cases, built by the handler from a checked message."""

from dataclasses import dataclass

from ekam_worker.domain.enums.source_stage import SourceStage


@dataclass(frozen=True)
class ProcessSourceDto:
    message_id: str
    source_id: str
    stage: SourceStage
