"""Handles process-source messages, like the server's controller handles a route: it checks the body,
turns it into a DTO and calls the use case. The queue router deletes the message when this returns."""

from typing import Any

from pydantic import ValidationError

from ekam_worker.modules.sources.application.dtos.process_source_dto import ProcessSourceDto
from ekam_worker.modules.sources.application.process_source_use_case import ProcessSourceUseCase
from ekam_worker.modules.sources.presentation.process_source_validation import ProcessSourceMessage
from ekam_worker.shared.core.errors import InvalidMessageError

MESSAGE_TYPE = "process-source"


class ProcessSourceHandler:
    def __init__(self, process_source: ProcessSourceUseCase) -> None:
        self._process_source = process_source

    def handle(self, body: dict[str, Any]) -> None:
        try:
            message = ProcessSourceMessage.model_validate(body)
        except ValidationError as error:
            raise InvalidMessageError(f"{error.error_count()} invalid field(s)") from error
        self._process_source.execute(
            ProcessSourceDto(
                message_id=message.message_id,
                source_id=message.payload.source_id,
                stage=message.payload.stage,
            )
        )
