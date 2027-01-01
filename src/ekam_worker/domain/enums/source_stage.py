"""The pipeline stages, in order. Keep in step with the server's SourceStage and the CHECK on sources.stage."""

from enum import StrEnum


class SourceStage(StrEnum):
    EXTRACT = "extract"
    CHUNK = "chunk"
    EMBED = "embed"
    STORE = "store"
