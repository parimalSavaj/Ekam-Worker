"""The S3 implementation of IStorageService: Amazon S3 in production, the Silo container locally. It reads
the files the server stored (the server owns the keys, see SourceStorageKeyMapper in the server)."""

from collections.abc import Iterator
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from ekam_worker.infrastructure.external_services.storage.storage_types import StorageObjectNotFoundError
from ekam_worker.shared.config.settings import Settings

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client

CHUNK_BYTES = 1024 * 1024


class S3StorageService:
    def __init__(self, settings: Settings) -> None:
        self._bucket = settings.s3_bucket
        self._client: S3Client = boto3.client(  # pyright: ignore[reportUnknownMemberType]
            "s3",
            region_name=settings.s3_region,
            endpoint_url=settings.s3_endpoint or None,
            aws_access_key_id=settings.s3_access_key_id.get_secret_value() if settings.s3_access_key_id else None,
            aws_secret_access_key=(
                settings.s3_secret_access_key.get_secret_value() if settings.s3_secret_access_key else None
            ),
            config=Config(
                # S3-compatible servers such as Silo are reached by path (http://host/bucket/key), like the server does.
                s3={"addressing_style": "path" if settings.s3_endpoint else "auto"},
                connect_timeout=5,
                read_timeout=30,
                retries={"max_attempts": 3, "mode": "standard"},
            ),
        )

    def stream(self, key: str) -> Iterator[bytes]:
        try:
            body = self._client.get_object(Bucket=self._bucket, Key=key)["Body"]
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                raise StorageObjectNotFoundError(key) from error
            raise
        try:
            yield from body.iter_chunks(CHUNK_BYTES)
        finally:
            body.close()

    def check_available(self) -> None:
        self._client.head_bucket(Bucket=self._bucket)
