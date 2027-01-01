"""A source's processing status. Keep in step with the server's SourceStatus and the CHECK on sources.status."""

from enum import StrEnum


class SourceStatus(StrEnum):
    STORED = "stored"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"
