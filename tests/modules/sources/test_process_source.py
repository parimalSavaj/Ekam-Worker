"""The status changes end to end (piece W2): the message the server sends after an upload goes through the
router, the process-source handler and the use case, which moves the source stored → processing → ready.
A repeated or late message changes nothing. These use web pages, which have no extractor yet; extract is
tested in test_extract_stage.py. Real PostgreSQL, ElasticMQ and Silo."""

import json
import logging
import time

import pytest

from ekam_worker.domain.enums.source_stage import SourceStage
from ekam_worker.infrastructure.external_services.extractors.text_file_extractor import TextFileExtractor
from ekam_worker.infrastructure.external_services.storage.storage_external_service import S3StorageService
from ekam_worker.infrastructure.repositories.source_pages.source_pages_repository import SourcePagesRepository
from ekam_worker.infrastructure.repositories.sources.sources_repository import SourcesRepository
from ekam_worker.modules.sources.application.extract_stage import ExtractStage
from ekam_worker.modules.sources.application.process_source_use_case import ProcessSourceUseCase
from ekam_worker.modules.sources.presentation.process_source_handler import MESSAGE_TYPE, ProcessSourceHandler
from ekam_worker.shared.config.settings import Settings
from ekam_worker.shared.services.database.pool import Pool
from ekam_worker.shared.services.queue.queue_router import QueueRouter
from ekam_worker.shared.services.queue.queue_service import SqsQueueService
from ekam_worker.shared.services.queue.queue_types import Outcome
from setup.database import SourceRow, TestDb
from setup.messages import process_source, receive_one
from setup.queue import TestQueue


class BrokenSourcesRepository(SourcesRepository):
    """A repository whose database is down."""

    def find_by_id(self, source_id: str) -> None:
        raise ConnectionError("database is down")


class FailsOnceBeforeReadyRepository(SourcesRepository):
    """The database goes away after the source was started, once: a crash between the two updates."""

    failed = False

    def mark_ready(self, source_id: str, stage: SourceStage) -> bool:
        if not self.failed:
            self.failed = True
            raise ConnectionError("database is down")
        return super().mark_ready(source_id, stage)


def logged(caplog: pytest.LogCaptureFixture, message: str) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.getMessage() == message]


def router_with(
    settings: Settings, queue_service: SqsQueueService, sources: SourcesRepository, pool: Pool
) -> QueueRouter:
    extract = ExtractStage(S3StorageService(settings), TextFileExtractor(), SourcePagesRepository(pool))
    handler = ProcessSourceHandler(ProcessSourceUseCase(sources, extract))
    return QueueRouter(settings, queue_service, {MESSAGE_TYPE: handler})


def source_of(db: TestDb, source_id: str) -> SourceRow:
    row = db.source(source_id)
    assert row is not None
    return row


def test_a_new_source_ends_ready_and_the_message_is_deleted(
    db: TestDb,
    queue: TestQueue,
    queue_service: SqsQueueService,
    router: QueueRouter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    source_id = db.add_source(name="report.pdf")
    before = source_of(db, source_id)
    queue.send(process_source(source_id))

    with caplog.at_level(logging.INFO, logger="ekam_worker"):
        outcome = router.handle(receive_one(queue_service))

    assert outcome is Outcome.HANDLED
    after = source_of(db, source_id)
    assert (after.status, after.stage, after.error_message) == ("ready", None, None)
    assert after.updated_at > before.updated_at
    [processing] = logged(caplog, "Source processing")
    assert processing.__dict__["sourceId"] == source_id
    assert processing.__dict__["stage"] == "extract"
    assert len(logged(caplog, "Source ready")) == 1
    assert queue.count() == 0


def test_a_repeated_message_changes_nothing(
    db: TestDb,
    queue: TestQueue,
    queue_service: SqsQueueService,
    router: QueueRouter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    source_id = db.add_source()
    queue.send(process_source(source_id, message_id="m-1"))
    router.handle(receive_one(queue_service))
    ready = source_of(db, source_id)

    queue.send(process_source(source_id, message_id="m-2"))
    with caplog.at_level(logging.INFO, logger="ekam_worker"):
        outcome = router.handle(receive_one(queue_service))

    assert outcome is Outcome.HANDLED
    assert source_of(db, source_id) == ready
    [skipped] = logged(caplog, "Message skipped: nothing left to do")
    assert skipped.__dict__["status"] == "ready"
    assert queue.count() == 0


def test_a_message_for_a_later_stage_does_not_touch_a_stored_source(
    db: TestDb, queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    source_id = db.add_source()
    before = source_of(db, source_id)
    queue.send(process_source(source_id, stage="chunk"))

    assert router.handle(receive_one(queue_service)) is Outcome.HANDLED
    assert source_of(db, source_id) == before
    assert queue.count() == 0


def test_a_late_message_for_another_stage_does_not_touch_a_processing_source(
    db: TestDb, queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    source_id = db.add_source(status="processing", stage="chunk")
    before = source_of(db, source_id)
    queue.send(process_source(source_id, stage="extract"))

    router.handle(receive_one(queue_service))

    assert source_of(db, source_id) == before


def test_a_failed_source_stays_failed(
    db: TestDb, queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    source_id = db.add_source(status="failed", stage="extract", error_message="The file could not be read.")
    before = source_of(db, source_id)
    queue.send(process_source(source_id))

    router.handle(receive_one(queue_service))

    assert source_of(db, source_id) == before


def test_a_source_left_processing_at_this_stage_ends_ready_and_its_recovery_count_resets(
    db: TestDb, queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    # The worker that started it crashed; the message came back.
    source_id = db.add_source(status="processing", stage="extract", recovery_attempts=2)
    queue.send(process_source(source_id))

    router.handle(receive_one(queue_service))

    after = source_of(db, source_id)
    assert (after.status, after.stage, after.recovery_attempts) == ("ready", None, 0)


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
    router = router_with(settings, queue_service, BrokenSourcesRepository(db.pool), db.pool)

    assert router.handle(receive_one(queue_service)) is Outcome.ERROR
    assert source_of(db, source_id).status == "stored"
    # Hidden for the 2-second visibility timeout, then SQS delivers it again.
    time.sleep(2.5)
    assert json.loads(receive_one(queue_service).body) == process_source(source_id)


def test_a_crash_after_the_start_keeps_the_message_and_its_second_delivery_makes_the_source_ready(
    db: TestDb, queue: TestQueue, settings: Settings, queue_service: SqsQueueService
) -> None:
    source_id = db.add_source()
    queue.send(process_source(source_id))
    router = router_with(settings, queue_service, FailsOnceBeforeReadyRepository(db.pool), db.pool)

    assert router.handle(receive_one(queue_service)) is Outcome.ERROR
    after_crash = source_of(db, source_id)
    assert (after_crash.status, after_crash.stage) == ("processing", "extract")

    time.sleep(2.5)
    assert router.handle(receive_one(queue_service)) is Outcome.HANDLED
    assert source_of(db, source_id).status == "ready"
    assert queue.count() == 0
