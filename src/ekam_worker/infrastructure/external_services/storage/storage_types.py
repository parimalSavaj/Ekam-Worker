"""Errors of the storage service."""


class StorageObjectNotFoundError(Exception):
    """No file at this key: removed from storage while its source row still exists."""
