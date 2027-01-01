"""The SQS implementation of IQueueService. Locally the ElasticMQ container, on AWS the real SQS."""

from typing import TYPE_CHECKING

import boto3
from botocore.config import Config

from ekam_worker.shared.config.settings import Settings
from ekam_worker.shared.services.queue.queue_types import ReceivedMessage

if TYPE_CHECKING:
    from mypy_boto3_sqs.client import SQSClient


class SqsQueueService:
    def __init__(self, settings: Settings) -> None:
        self._queue_url = settings.sqs_queue_url
        self._client: SQSClient = boto3.client(  # pyright: ignore[reportUnknownMemberType]
            "sqs",
            region_name=settings.aws_region,
            endpoint_url=settings.sqs_endpoint_url or None,
            aws_access_key_id=settings.aws_access_key_id.get_secret_value() if settings.aws_access_key_id else None,
            aws_secret_access_key=(
                settings.aws_secret_access_key.get_secret_value() if settings.aws_secret_access_key else None
            ),
            config=Config(
                # The receive call waits up to 20 seconds for a message, so reads need longer than that.
                connect_timeout=5,
                read_timeout=30,
                retries={"max_attempts": 3, "mode": "standard"},
            ),
        )

    def receive(self, max_messages: int, wait_seconds: int, visibility_seconds: int) -> list[ReceivedMessage]:
        response = self._client.receive_message(
            QueueUrl=self._queue_url,
            MaxNumberOfMessages=max_messages,
            WaitTimeSeconds=wait_seconds,
            VisibilityTimeout=visibility_seconds,
            MessageSystemAttributeNames=["ApproximateReceiveCount"],
        )
        return [
            ReceivedMessage(
                body=message.get("Body", ""),
                receipt_handle=message.get("ReceiptHandle", ""),
                receive_count=int(message.get("Attributes", {}).get("ApproximateReceiveCount", "1")),
                sqs_message_id=message.get("MessageId", ""),
            )
            for message in response.get("Messages", [])
        ]

    def delete(self, receipt_handle: str) -> None:
        self._client.delete_message(QueueUrl=self._queue_url, ReceiptHandle=receipt_handle)

    def check_available(self) -> None:
        self._client.get_queue_attributes(QueueUrl=self._queue_url, AttributeNames=["QueueArn"])
