"""Fixtures for every test. The helpers behind them are in tests/setup/, like the server's tests/setup.

Real services, started once per run with Testcontainers: PostgreSQL with the server's migrations,
ElasticMQ for SQS and Silo for object storage. Docker must be running.
"""

from collections.abc import Generator, Iterator

import pytest
from psycopg_pool import ConnectionPool

from ekam_worker.app import create_router
from ekam_worker.shared.config.settings import Settings
from ekam_worker.shared.services.database.pool import Pool
from ekam_worker.shared.services.queue.queue_router import QueueRouter
from ekam_worker.shared.services.queue.queue_service import SqsQueueService
from setup.database import TestDb, start_database
from setup.queue import Sqs, TestQueue, start_sqs
from setup.storage import ACCESS_KEY, REGION, SECRET_KEY, TestStorage, start_storage


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    with start_database() as url:
        yield url


@pytest.fixture(scope="session")
def sqs() -> Iterator[Sqs]:
    with start_sqs() as sqs:
        yield sqs


@pytest.fixture(scope="session")
def storage() -> Iterator[TestStorage]:
    with start_storage() as storage:
        yield storage


@pytest.fixture(scope="session")
def pool(database_url: str) -> Iterator[Pool]:
    pool: Pool = ConnectionPool(database_url, min_size=1, max_size=8, open=False)
    with pool:
        yield pool


@pytest.fixture
def queue(sqs: Sqs) -> TestQueue:
    return TestQueue.create(sqs)


@pytest.fixture
def settings(database_url: str, queue: TestQueue, storage: TestStorage) -> Settings:
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]  # never read a developer's .env in tests
        database_url=database_url,  # pyright: ignore[reportArgumentType]
        sqs_queue_url=queue.url,
        sqs_endpoint_url=queue.sqs.endpoint,
        aws_access_key_id="x",  # pyright: ignore[reportArgumentType]
        aws_secret_access_key="x",  # pyright: ignore[reportArgumentType]
        s3_bucket=storage.bucket,
        s3_region=REGION,
        s3_endpoint=storage.endpoint,
        s3_access_key_id=ACCESS_KEY,  # pyright: ignore[reportArgumentType]
        s3_secret_access_key=SECRET_KEY,  # pyright: ignore[reportArgumentType]
        worker_wait_time_seconds=0,
        worker_visibility_timeout_seconds=2,
        log_format="text",
    )


@pytest.fixture
def queue_service(settings: Settings) -> SqsQueueService:
    return SqsQueueService(settings)


@pytest.fixture
def router(settings: Settings, queue_service: SqsQueueService, pool: Pool) -> QueueRouter:
    """The router with the handlers app.py registers, as in production."""
    return create_router(settings, queue_service, pool)


@pytest.fixture
def db(pool: Pool) -> Generator[TestDb]:
    test_db = TestDb.seed(pool)
    yield test_db
    test_db.clean()
