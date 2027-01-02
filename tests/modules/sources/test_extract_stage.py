"""Extract end to end (piece W3): the file the server stored is read from Silo, its text saved in source_pages,
and the source becomes ready. Repeats keep one copy. Real PostgreSQL, ElasticMQ and Silo."""

import logging
import time
from collections.abc import Iterator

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
from setup.database import TestDb
from setup.messages import process_source, receive_one
from setup.queue import TestQueue
from setup.storage import TestStorage


class FailsOnceBeforeReadyRepository(SourcesRepository):
    """The database goes away after the pages were saved, once: a crash between extract and ready."""

    failed = False

    def mark_ready(self, source_id: str, stage: SourceStage) -> bool:
        if not self.failed:
            self.failed = True
            raise ConnectionError("database is down")
        return super().mark_ready(source_id, stage)


class DeletesTheSourceWhileReading(S3StorageService):
    """The user deletes the source while its file is being read."""

    def __init__(self, settings: Settings, db: TestDb, source_id: str) -> None:
        super().__init__(settings)
        self._db = db
        self._source_id = source_id

    def stream(self, key: str) -> Iterator[bytes]:
        for piece in super().stream(key):
            yield piece
            self._db.delete_source(self._source_id)


def router_with(
    settings: Settings,
    queue_service: SqsQueueService,
    pool: Pool,
    sources: SourcesRepository | None = None,
    storage: S3StorageService | None = None,
) -> QueueRouter:
    extract = ExtractStage(storage or S3StorageService(settings), TextFileExtractor(), SourcePagesRepository(pool))
    handler = ProcessSourceHandler(ProcessSourceUseCase(sources or SourcesRepository(pool), extract))
    return QueueRouter(settings, queue_service, {MESSAGE_TYPE: handler})


def logged(caplog: pytest.LogCaptureFixture, message: str) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.getMessage() == message]


def add_text_file(db: TestDb, storage: TestStorage, content: bytes, **values: object) -> str:
    source_id = db.add_source(type="text_file", name="notes.txt", size_bytes=len(content), **values)  # pyright: ignore[reportArgumentType]
    storage.put(db.storage_key(source_id), content)
    return source_id


def test_a_text_file_is_extracted_into_pages_and_the_source_becomes_ready(
    db: TestDb,
    storage: TestStorage,
    queue: TestQueue,
    queue_service: SqsQueueService,
    router: QueueRouter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    source_id = add_text_file(db, storage, b"# Notes\r\n\r\nFirst page.\fSecond page.\n")
    queue.send(process_source(source_id))

    with caplog.at_level(logging.INFO, logger="ekam_worker"):
        outcome = router.handle(receive_one(queue_service))

    assert outcome is Outcome.HANDLED
    assert db.pages(source_id) == [(1, "# Notes\n\nFirst page.", 20), (2, "Second page.\n", 13)]
    row = db.source(source_id)
    assert row is not None and (row.status, row.stage) == ("ready", None)
    [extracted] = logged(caplog, "Source extracted")
    assert extracted.__dict__["pageCount"] == 2
    # The characters saved, as in source_pages: without the \r of the \r\n line endings and the form feed.
    assert extracted.__dict__["characterCount"] == 33 == sum(char_count for _, _, char_count in db.pages(source_id))
    assert queue.count() == 0


def test_a_repeated_message_keeps_one_copy_of_the_pages(
    db: TestDb, storage: TestStorage, queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    source_id = add_text_file(db, storage, b"one\ftwo")
    queue.send(process_source(source_id, message_id="m-1"))
    router.handle(receive_one(queue_service))
    pages, row = db.pages(source_id), db.source(source_id)

    queue.send(process_source(source_id, message_id="m-2"))
    router.handle(receive_one(queue_service))

    assert db.pages(source_id) == pages == [(1, "one", 3), (2, "two", 3)]
    assert db.source(source_id) == row


def test_a_crash_after_the_pages_were_saved_still_ends_ready_with_one_copy(
    db: TestDb, storage: TestStorage, queue: TestQueue, settings: Settings, queue_service: SqsQueueService
) -> None:
    source_id = add_text_file(db, storage, b"one\ftwo")
    queue.send(process_source(source_id))
    router = router_with(settings, queue_service, db.pool, sources=FailsOnceBeforeReadyRepository(db.pool))

    assert router.handle(receive_one(queue_service)) is Outcome.ERROR
    assert len(db.pages(source_id)) == 2
    time.sleep(2.5)
    assert router.handle(receive_one(queue_service)) is Outcome.HANDLED

    assert db.pages(source_id) == [(1, "one", 3), (2, "two", 3)]
    row = db.source(source_id)
    assert row is not None and row.status == "ready"


def test_pages_left_by_an_earlier_longer_run_are_replaced(
    db: TestDb, storage: TestStorage, queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    # A worker crashed after saving pages of an older version of the run; the message came back.
    source_id = add_text_file(db, storage, b"new", status="processing", stage="extract")
    SourcePagesRepository(db.pool).replace_pages(source_id, ["old 1", "old 2", "old 3"])
    queue.send(process_source(source_id))

    router.handle(receive_one(queue_service))

    assert db.pages(source_id) == [(1, "new", 3)]


def test_an_empty_text_file_becomes_ready_without_pages_and_a_warning(
    db: TestDb,
    storage: TestStorage,
    queue: TestQueue,
    queue_service: SqsQueueService,
    router: QueueRouter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    source_id = add_text_file(db, storage, b" \n\n ")
    queue.send(process_source(source_id))

    with caplog.at_level(logging.INFO, logger="ekam_worker"):
        router.handle(receive_one(queue_service))

    assert db.pages(source_id) == []
    row = db.source(source_id)
    assert row is not None and row.status == "ready"
    assert len(logged(caplog, "Source has no text")) == 1


def test_a_pdf_has_no_extractor_yet_and_becomes_ready_without_pages(
    db: TestDb, queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    source_id = db.add_source(type="pdf", name="report.pdf", size_bytes=10)
    queue.send(process_source(source_id))

    assert router.handle(receive_one(queue_service)) is Outcome.HANDLED

    assert db.pages(source_id) == []
    row = db.source(source_id)
    assert row is not None and row.status == "ready"


def test_a_file_that_is_not_utf8_keeps_the_message_and_the_source_processing(
    db: TestDb, storage: TestStorage, queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    # W5 marks it failed with "The file is not UTF-8 text."; until then the message is tried again.
    source_id = add_text_file(db, storage, b"caf\xe9")
    queue.send(process_source(source_id))

    assert router.handle(receive_one(queue_service)) is Outcome.ERROR

    row = db.source(source_id)
    assert row is not None and (row.status, row.stage) == ("processing", "extract")
    assert queue.count() == 1


def test_a_file_missing_from_storage_keeps_the_message_so_it_comes_back(
    db: TestDb, queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    source_id = db.add_source(type="text_file", name="gone.txt", size_bytes=3)
    queue.send(process_source(source_id))

    assert router.handle(receive_one(queue_service)) is Outcome.ERROR
    time.sleep(2.5)
    assert receive_one(queue_service).body


def test_a_source_deleted_while_it_is_read_saves_nothing(
    db: TestDb,
    storage: TestStorage,
    queue: TestQueue,
    settings: Settings,
    queue_service: SqsQueueService,
    caplog: pytest.LogCaptureFixture,
) -> None:
    source_id = add_text_file(db, storage, b"text")
    queue.send(process_source(source_id))
    router = router_with(
        settings, queue_service, db.pool, storage=DeletesTheSourceWhileReading(settings, db, source_id)
    )

    with caplog.at_level(logging.INFO, logger="ekam_worker"):
        assert router.handle(receive_one(queue_service)) is Outcome.HANDLED

    assert db.source(source_id) is None
    assert db.pages(source_id) == []
    assert len(logged(caplog, "Source deleted while it was extracted")) == 1
    assert queue.count() == 0


def test_a_50_mb_text_file_is_extracted_well_within_the_visibility_timeout(
    db: TestDb, storage: TestStorage, queue: TestQueue, queue_service: SqsQueueService, router: QueueRouter
) -> None:
    # 50 MB is the server's upload limit; the live worker hides a message for 60 seconds.
    line = ("Grüße aus Ekam, a line of text with some words in it. " * 2 + "\n").encode()
    content = line * (50 * 1024 * 1024 // len(line))
    source_id = add_text_file(db, storage, content)
    queue.send(process_source(source_id))

    started = time.monotonic()
    assert router.handle(receive_one(queue_service)) is Outcome.HANDLED
    elapsed = time.monotonic() - started

    pages = db.pages(source_id)
    assert sum(char_count for _, _, char_count in pages) == len(content.decode())
    assert all(char_count <= 100_000 for _, _, char_count in pages)
    assert elapsed < 30, f"took {elapsed:.1f} s"
