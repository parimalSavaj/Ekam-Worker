"""The S3 storage service against Silo: files come in pieces, a missing file says so."""

import pytest

from ekam_worker.infrastructure.external_services.storage.storage_external_service import (
    CHUNK_BYTES,
    S3StorageService,
)
from ekam_worker.infrastructure.external_services.storage.storage_types import StorageObjectNotFoundError
from ekam_worker.shared.config.settings import Settings
from setup.storage import TestStorage


def test_streams_a_file_in_pieces_of_at_most_one_mb(settings: Settings, storage: TestStorage) -> None:
    content = bytes(range(256)) * (10 * 1024)  # 2.5 MB
    storage.put("tests/stream.bin", content)

    pieces = list(S3StorageService(settings).stream("tests/stream.bin"))

    assert b"".join(pieces) == content
    assert len(pieces) == 3
    assert all(len(piece) <= CHUNK_BYTES for piece in pieces)


def test_a_missing_file_raises_not_found(settings: Settings) -> None:
    with pytest.raises(StorageObjectNotFoundError):
        list(S3StorageService(settings).stream("tests/does-not-exist"))


def test_check_available_passes_for_the_bucket_and_fails_for_another(settings: Settings) -> None:
    S3StorageService(settings).check_available()

    with pytest.raises(Exception):  # noqa: B017 - any error: the bucket cannot be reached
        S3StorageService(settings.model_copy(update={"s3_bucket": "no-such-bucket"})).check_available()
