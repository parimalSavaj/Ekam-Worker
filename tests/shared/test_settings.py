"""Settings: read from the environment, same database parts as the server. No containers needed."""

import pytest
from pydantic import ValidationError

from ekam_worker.shared.config.settings import Settings


def make_settings(**values: object) -> Settings:
    return Settings(_env_file=None, sqs_queue_url="http://queue", s3_bucket="b", **values)  # pyright: ignore[reportCallIssue, reportArgumentType]


def test_builds_the_connection_from_the_same_parts_the_server_uses() -> None:
    settings = make_settings(db_host="db", db_port=5433, db_user="ekam", db_password="p@ss word", db_name="ekam")

    assert "host=db" in settings.conninfo
    assert "port=5433" in settings.conninfo
    assert "dbname=ekam" in settings.conninfo
    # A password with spaces or symbols still works, because it is quoted instead of put in a URL.
    assert "password='p@ss word'" in settings.conninfo


def test_prefers_database_url() -> None:
    settings = make_settings(database_url="postgresql://u:p@h:1/d", db_user="other", db_name="other")

    assert settings.conninfo == "postgresql://u:p@h:1/d"


def test_refuses_to_start_without_a_database() -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        make_settings()


def test_hides_secrets_when_printed() -> None:
    settings = make_settings(
        database_url="postgresql://u:hunter2@h/d", aws_secret_access_key="opensesame", s3_secret_access_key="letmein"
    )

    assert "hunter2" not in repr(settings)
    assert "opensesame" not in repr(settings)
    assert "letmein" not in repr(settings)
