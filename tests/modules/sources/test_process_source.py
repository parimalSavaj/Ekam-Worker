"""Piece W1 end to end: the message the server sends after an upload goes through the router, the
process-source handler and the use case, which logs the source. Real PostgreSQL and ElasticMQ."""

import json
import logging
import time

import pytest

from ekam_worker.infrastructure.repositories.sources.sources_repository import SourcesRepository
from ekam_worker.modules.sources.application.receive_source_use_case import ReceiveSourceUseCase
from ekam_worker.modules.sources.presentation.process_source_handler import MESSAGE_TYPE, ProcessSourceHandler
from ekam_worker.shared.config.settings import Settings
from ekam_worker.shared.services.queue.queue_router import QueueRouter
from ekam_worker.shared.services.queue.queue_service import SqsQueueService
from ekam_worker.shared.services.queue.queue_types import Outcome
from setup.database import TestDb
from setup.messages import process_source, receive_one
from setup.queue import TestQueue


class BrokenSourcesRepository(SourcesRepository):
    """A repository whose database is down."""

    def find_by_id(self, source_id: str) -> None:
        raise ConnectionError("database is down")


def logged(caplog: pytest.LogCaptureFixture, message: str) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.getMessage() == message]


def test_logs_the_source_and_deletes_the_message(
    db: TestDb,
    queue: TestQueue,
    queue_service: SqsQueueService,
    router: QueueRouter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    source_id = db.add_source(name="report.pdf")
    queue.send(process_source(source_id))

    with caplog.at_level(logging.INFO, logger="ekam_worker"):
        outcome = router.handle(receive_one(queue_service))

    assert outcome is Outcome.HANDLED
    [record] = logged(caplog, "Source received")
    assert record.__dict__["sourceId"] == source_id
    assert record.__dict__["sourceName"] == "report.pdf"
    assert record.__dict__["sourceType"] == "web_page"
    assert record.__dict__["status"] == "stored"
    assert queue.count() == 0


def test_does_not_change_the_source(
    db: TestDb, queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    source_id = db.add_source()
    queue.send(process_source(source_id))

    router.handle(receive_one(queue_service))

    assert db.status(source_id) == "stored"


def test_deletes_the_message_of_a_source_that_no_longer_exists(
    db: TestDb,
    queue: TestQueue,
    queue_service: SqsQueueService,
    router: QueueRouter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    source_id = db.add_source()
    db.delete_source(source_id)
    queue.send(process_source(source_id))

    with caplog.at_level(logging.INFO, logger="ekam_worker"):
        outcome = router.handle(receive_one(queue_service))

    assert outcome is Outcome.HANDLED
    assert len(logged(caplog, "Source not found")) == 1
    assert queue.count() == 0


def test_deletes_a_process_source_message_with_a_wrong_body(
    queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    queue.send({"messageId": "m", "type": "process-source", "payload": {"sourceId": "s", "stage": "draw"}})

    assert router.handle(receive_one(queue_service)) is Outcome.INVALID
    assert queue.count() == 0


def test_keeps_the_message_when_the_database_is_down_so_it_comes_back(
    db: TestDb, queue: TestQueue, settings: Settings, queue_service: SqsQueueService
) -> None:
    source_id = db.add_source()
    queue.send(process_source(source_id))
    handler = ProcessSourceHandler(ReceiveSourceUseCase(BrokenSourcesRepository(db.pool)))
    router = QueueRouter(settings, queue_service, {MESSAGE_TYPE: handler})

    assert router.handle(receive_one(queue_service)) is Outcome.ERROR
    # Hidden for the 2-second visibility timeout, then SQS delivers it again.
    time.sleep(2.5)
    assert json.loads(receive_one(queue_service).body) == process_source(source_id)
