"""The queue router with a stand-in handler: routing by type, when a message is deleted or kept, and the
receive loop. Real ElasticMQ."""

import json
import threading
import time
from typing import Any

from ekam_worker.shared.config.settings import Settings
from ekam_worker.shared.core.errors import InvalidMessageError
from ekam_worker.shared.services.queue.queue_router import QueueRouter
from ekam_worker.shared.services.queue.queue_service import SqsQueueService
from ekam_worker.shared.services.queue.queue_types import Outcome
from setup.messages import receive_one
from setup.queue import TestQueue


class RecordingHandler:
    """Remembers every body it got. error makes every call raise it."""

    def __init__(self, error: Exception | None = None) -> None:
        self.bodies: list[dict[str, Any]] = []
        self.error = error

    def handle(self, body: dict[str, Any]) -> None:
        self.bodies.append(body)
        if self.error is not None:
            raise self.error


def router_with(settings: Settings, queue_service: SqsQueueService, handler: RecordingHandler) -> QueueRouter:
    return QueueRouter(settings, queue_service, {"greet": handler})


def test_hands_the_message_to_the_handler_of_its_type_and_deletes_it(
    settings: Settings, queue_service: SqsQueueService, queue: TestQueue
) -> None:
    handler = RecordingHandler()
    queue.send({"type": "greet", "name": "Ekam"})

    outcome = router_with(settings, queue_service, handler).handle(receive_one(queue_service))

    assert outcome is Outcome.HANDLED
    assert handler.bodies == [{"type": "greet", "name": "Ekam"}]
    assert queue.count() == 0


def test_deletes_a_message_that_is_not_json_or_has_an_unknown_type(
    settings: Settings, queue_service: SqsQueueService, queue: TestQueue
) -> None:
    handler = RecordingHandler()
    router = router_with(settings, queue_service, handler)
    for body in ["not json", "[1, 2]", json.dumps({"type": "unknown"}), json.dumps({"no": "type"})]:
        queue.send(body)

        assert router.handle(receive_one(queue_service)) is Outcome.INVALID

    assert handler.bodies == []
    assert queue.count() == 0


def test_deletes_a_message_its_handler_calls_invalid(
    settings: Settings, queue_service: SqsQueueService, queue: TestQueue
) -> None:
    queue.send({"type": "greet"})
    router = router_with(settings, queue_service, RecordingHandler(InvalidMessageError("no name")))

    assert router.handle(receive_one(queue_service)) is Outcome.INVALID
    assert queue.count() == 0


def test_keeps_a_message_whose_handler_fails_so_it_comes_back(
    settings: Settings, queue_service: SqsQueueService, queue: TestQueue
) -> None:
    queue.send({"type": "greet"})
    router = router_with(settings, queue_service, RecordingHandler(ConnectionError("database is down")))

    assert router.handle(receive_one(queue_service)) is Outcome.ERROR
    # Hidden for the 2-second visibility timeout, then SQS delivers it again.
    time.sleep(2.5)
    assert json.loads(receive_one(queue_service).body) == {"type": "greet"}


def test_run_handles_every_message_then_stops_when_told(
    settings: Settings, queue_service: SqsQueueService, queue: TestQueue
) -> None:
    handler = RecordingHandler()
    for index in range(3):
        queue.send({"type": "greet", "index": index})
    stop = threading.Event()
    thread = threading.Thread(target=router_with(settings, queue_service, handler).run, args=(stop,))

    thread.start()
    deadline = time.monotonic() + 10
    while queue.count() and time.monotonic() < deadline:
        time.sleep(0.1)
    stop.set()
    thread.join(timeout=5)

    assert sorted(body["index"] for body in handler.bodies) == [0, 1, 2]
    assert queue.count() == 0
    assert not thread.is_alive()
