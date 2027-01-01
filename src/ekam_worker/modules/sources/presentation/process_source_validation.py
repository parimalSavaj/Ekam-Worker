"""The body of a process-source message, like the server's request validation. The server sends it after
saving a source (QueueMessage in server/src/shared/services/queue/queue.types.ts): keep both in step.
The body only carries ids: the worker always loads fresh data from the database."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ekam_worker.domain.enums.source_stage import SourceStage


class ProcessSourcePayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    source_id: str = Field(alias="sourceId")
    stage: SourceStage


class ProcessSourceMessage(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    # A new UUID for every send, so log lines of one message can be found together.
    message_id: str = Field(alias="messageId")
    type: Literal["process-source"]
    payload: ProcessSourcePayload
