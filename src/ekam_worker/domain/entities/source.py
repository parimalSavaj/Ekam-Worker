"""A source as the worker sees it: the columns it needs, nothing more."""

from dataclasses import dataclass

from ekam_worker.domain.enums.source_status import SourceStatus
from ekam_worker.domain.enums.source_type import SourceType


@dataclass(frozen=True)
class SourceEntity:
    id: str
    knowledge_base_id: str
    type: SourceType
    name: str
    status: SourceStatus
