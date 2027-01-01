"""The receive loop, like the server's router: it receives messages, reads their "type" and hands each one
to the handler registered for that type in app.py. It deletes a message only after its handler finished.
"""

import json
import logging
import threading
from collections.abc import Mapping
from typing import Any, cast

from ekam_worker.shared.config.settings import Settings
from ekam_worker.shared.core.errors import InvalidMessageError
from ekam_worker.shared.services.queue.queue_service_interface import IQueueService
from ekam_worker.shared.services.queue.queue_types import IMessageHandler, Outcome, ReceivedMessage

logger = logging.getLogger(__name__)


class QueueRouter:
    def __init__(self, settings: Settings, queue: IQueueService, handlers: Mapping[str, IMessageHandler]) -> None:
        self._settings = settings
        self._queue = queue
        self._handlers = handlers

    def run(self, stop: threading.Event) -> None:
        """Receives and handles messages until stop is set. A message being handled is always finished."""
        while not stop.is_set():
            try:
                messages = self._queue.receive(
                    max_messages=1,
                    wait_seconds=self._settings.worker_wait_time_seconds,
                    visibility_seconds=self._settings.worker_visibility_timeout_seconds,
                )
            except Exception:
                logger.exception("Could not receive from the queue")
                stop.wait(5)
                continue
            for message in messages:
                self.handle(message)

    def handle(self, message: ReceivedMessage) -> Outcome:
        context = {"sqsMessageId": message.sqs_message_id}
        body = _read_body(message.body)
        handler = self._handlers.get(str(body.get("type"))) if body is not None else None
        if body is None or handler is None:
            logger.warning("Message could not be read or has an unknown type", extra=context)
            return self._delete(message, Outcome.INVALID)

        try:
            handler.handle(body)
        except InvalidMessageError as error:
            logger.warning("Message could not be read", extra={**context, "reason": str(error)})
            return self._delete(message, Outcome.INVALID)
        except Exception:
            # Not deleted: SQS delivers the message again once its visibility timeout runs out.
            logger.exception("Message handling failed; it will come back", extra=context)
            return Outcome.ERROR
        return self._delete(message, Outcome.HANDLED)

    def _delete(self, message: ReceivedMessage, outcome: Outcome) -> Outcome:
        try:
            self._queue.delete(message.receipt_handle)
        except Exception:
            logger.exception("Could not delete the message", extra={"sqsMessageId": message.sqs_message_id})
            return Outcome.ERROR
        return outcome


def _read_body(text: str) -> dict[str, Any] | None:
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return cast(dict[str, Any], value) if isinstance(value, dict) else None
