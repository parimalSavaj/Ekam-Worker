"""What the worker needs from object storage. Stages depend on this, not on boto3."""

from collections.abc import Iterator
from typing import Protocol


class IStorageService(Protocol):
    def stream(self, key: str) -> Iterator[bytes]:
        """The file's bytes in pieces of at most about 1 MB, so a big file is never held in memory at once.
        Raises StorageObjectNotFoundError when no file has this key."""
        ...

    def check_available(self) -> None:
        """Raises when the bucket cannot be reached."""
        ...
