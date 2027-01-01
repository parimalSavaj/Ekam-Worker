"""Test queue: ElasticMQ (an SQS-compatible server), one fresh queue per test."""

import json
import time
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import boto3
from testcontainers.core.container import DockerContainer

ELASTICMQ_IMAGE = "softwaremill/elasticmq-native:1.7.1"


@dataclass(frozen=True)
class Sqs:
    endpoint: str

    def client(self) -> Any:
        return boto3.client(  # pyright: ignore[reportUnknownMemberType]
            "sqs", endpoint_url=self.endpoint, region_name="us-east-1", aws_access_key_id="x", aws_secret_access_key="x"
        )


@contextmanager
def start_sqs() -> Generator[Sqs]:
    """Starts ElasticMQ and waits until it answers."""
    with DockerContainer(ELASTICMQ_IMAGE).with_exposed_ports(9324) as container:
        sqs = Sqs(f"http://{container.get_container_host_ip()}:{container.get_exposed_port(9324)}")
        deadline = time.monotonic() + 30
        while True:
            try:
                sqs.client().list_queues()
                break
            except Exception:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.3)
        yield sqs


@dataclass(frozen=True)
class TestQueue:
    """One queue of its own for a test, so tests never see each other's messages."""

    __test__ = False  # not a test class, despite the name

    url: str
    sqs: Sqs

    @classmethod
    def create(cls, sqs: Sqs) -> TestQueue:
        name = f"test-{uuid.uuid4().hex[:12]}"
        url = sqs.client().create_queue(QueueName=name, Attributes={"VisibilityTimeout": "30"})["QueueUrl"]
        return cls(url=url, sqs=sqs)

    def send(self, body: dict[str, Any] | str) -> None:
        text = body if isinstance(body, str) else json.dumps(body)
        self.sqs.client().send_message(QueueUrl=self.url, MessageBody=text)

    def count(self) -> int:
        """Messages still in the queue, visible or being handled."""
        attributes = self.sqs.client().get_queue_attributes(
            QueueUrl=self.url,
            AttributeNames=["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"],
        )["Attributes"]
        return int(attributes["ApproximateNumberOfMessages"]) + int(attributes["ApproximateNumberOfMessagesNotVisible"])
