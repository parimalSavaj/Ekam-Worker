"""The process-source message body the server sends. No containers needed."""

import pytest
from pydantic import ValidationError

from ekam_worker.domain.enums.source_stage import SourceStage
from ekam_worker.modules.sources.presentation.process_source_validation import ProcessSourceMessage


def test_reads_the_body_the_server_sends() -> None:
    message = ProcessSourceMessage.model_validate(
        {"messageId": "m", "type": "process-source", "payload": {"sourceId": "s", "stage": "extract", "extra": 1}}
    )

    assert message.message_id == "m"
    assert message.payload.source_id == "s"
    assert message.payload.stage is SourceStage.EXTRACT


@pytest.mark.parametrize(
    "body",
    [
        {"messageId": "m", "type": "process-source", "payload": {"sourceId": "s", "stage": "draw"}},
        {"messageId": "m", "type": "delete-files", "payload": {"sourceId": "s", "stage": "extract"}},
        {"messageId": "m", "type": "process-source", "payload": {"stage": "extract"}},
        {"type": "process-source", "payload": {"sourceId": "s", "stage": "extract"}},
    ],
)
def test_refuses_a_body_that_does_not_match(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ProcessSourceMessage.model_validate(body)
