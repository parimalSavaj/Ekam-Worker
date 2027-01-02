"""Test storage: Silo (an S3-compatible server, the same image as local development and the server's
tests), with one bucket for the whole run. Keys contain the source id, so tests never share a file."""

import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import boto3
from botocore.config import Config
from testcontainers.core.container import DockerContainer

# Keep in step with docker-compose.yml in the root repository and the server's tests/setup/global-setup.ts.
SILO_IMAGE = "pgsty/silo:RELEASE.2026-11-12T00-00-00Z"
ACCESS_KEY = "test-access-key"
SECRET_KEY = "test-secret-key"
BUCKET = "ekam-test"
REGION = "us-east-1"


@dataclass(frozen=True)
class TestStorage:
    """Puts files where the server would have stored them."""

    __test__ = False  # not a test class, despite the name

    endpoint: str
    bucket: str = BUCKET

    def client(self) -> Any:
        return boto3.client(  # pyright: ignore[reportUnknownMemberType]
            "s3",
            endpoint_url=self.endpoint,
            region_name=REGION,
            aws_access_key_id=ACCESS_KEY,
            aws_secret_access_key=SECRET_KEY,
            config=Config(s3={"addressing_style": "path"}),
        )

    def put(self, key: str, body: bytes) -> None:
        self.client().put_object(Bucket=self.bucket, Key=key, Body=body)


@contextmanager
def start_storage() -> Generator[TestStorage]:
    """Starts Silo, waits until it answers and creates the bucket."""
    container = (
        DockerContainer(SILO_IMAGE)
        .with_command("server /data")
        .with_env("MINIO_ROOT_USER", ACCESS_KEY)
        .with_env("MINIO_ROOT_PASSWORD", SECRET_KEY)
        .with_exposed_ports(9000)
    )
    with container:
        storage = TestStorage(f"http://{container.get_container_host_ip()}:{container.get_exposed_port(9000)}")
        deadline = time.monotonic() + 60
        while True:
            try:
                storage.client().create_bucket(Bucket=BUCKET)
                break
            except Exception:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.5)
        yield storage
