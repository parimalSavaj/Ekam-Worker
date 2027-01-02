"""Wires the worker, like the server's app.ts: it opens the database pool and the queue, and registers one
handler per message type, the way app.ts registers routes. A new message type is a new module whose
handler is added to handlers() here."""

import logging
import threading
from collections.abc import Mapping

from ekam_worker.infrastructure.external_services.storage.storage_external_service import S3StorageService
from ekam_worker.modules.sources.presentation.process_source_handler import MESSAGE_TYPE as PROCESS_SOURCE
from ekam_worker.modules.sources.sources_factory import SourcesFactory
from ekam_worker.shared.config.settings import Settings
from ekam_worker.shared.services.database.pool import Pool, create_pool
from ekam_worker.shared.services.queue.queue_router import QueueRouter
from ekam_worker.shared.services.queue.queue_service import SqsQueueService
from ekam_worker.shared.services.queue.queue_service_interface import IQueueService
from ekam_worker.shared.services.queue.queue_types import IMessageHandler

logger = logging.getLogger(__name__)


def handlers(settings: Settings, pool: Pool) -> Mapping[str, IMessageHandler]:
    """Message type → handler."""
    return {PROCESS_SOURCE: SourcesFactory.create(settings, pool)}


def create_router(settings: Settings, queue: IQueueService, pool: Pool) -> QueueRouter:
    return QueueRouter(settings, queue, handlers(settings, pool))


def consume(settings: Settings, stop: threading.Event) -> None:
    """Runs WORKER_CONCURRENCY receive loops until stop is set."""
    queue = SqsQueueService(settings)
    with create_pool(settings) as pool:
        router = create_router(settings, queue, pool)
        threads = [
            threading.Thread(target=router.run, args=(stop,), name=f"consumer-{index}")
            for index in range(settings.worker_concurrency)
        ]
        logger.info("Consumer started", extra={"concurrency": settings.worker_concurrency})
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    logger.info("Consumer stopped")


def check_health(settings: Settings) -> bool:
    """True when the database, the queue and the storage bucket answer."""
    ok = True
    try:
        with create_pool(settings) as pool, pool.connection() as conn:
            conn.execute("SELECT 1")
    except Exception:
        logger.exception("Database is not available")
        ok = False
    try:
        SqsQueueService(settings).check_available()
    except Exception:
        logger.exception("Queue is not available")
        ok = False
    try:
        S3StorageService(settings).check_available()
    except Exception:
        logger.exception("Storage is not available")
        ok = False
    if ok:
        logger.info("Database, queue and storage are available")
    return ok
