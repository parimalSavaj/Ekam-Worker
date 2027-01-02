"""Settings, read once from the environment (and a .env file in the working directory)."""

from functools import lru_cache
from typing import Literal

from psycopg.conninfo import make_conninfo
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every setting the worker uses. Nothing else reads the environment."""

    # env_ignore_empty: a variable set to "" (as docker compose does for unset values) counts as not set.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True)

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # "json" in containers and production, "text" is easier to read in a terminal.
    log_format: Literal["json", "text"] = "json"

    # The database: either one DATABASE_URL, or the same DB_* parts the server uses.
    database_url: SecretStr | None = None
    db_host: str = "localhost"
    db_port: int = 5432
    db_user: str | None = None
    db_password: SecretStr | None = None
    db_name: str | None = None
    db_pool_max: int = Field(default=5, ge=1)
    db_connect_timeout_seconds: int = Field(default=5, ge=1)

    # SQS. An empty endpoint means real AWS SQS; locally it is the ElasticMQ container.
    sqs_queue_url: str
    sqs_endpoint_url: str | None = None
    aws_region: str = "us-east-1"
    # Only for local SQS. On AWS leave both empty, so the IAM role of the container is used.
    aws_access_key_id: SecretStr | None = None
    aws_secret_access_key: SecretStr | None = None

    # Object storage with the uploaded files: the same S3_* values as the server. An empty endpoint means
    # Amazon S3; locally it is the Silo container. On AWS leave the keys empty, so the IAM role is used.
    s3_bucket: str
    s3_region: str = "us-east-1"
    s3_endpoint: str | None = None
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None

    # The consumer.
    worker_concurrency: int = Field(default=1, ge=1, le=32)
    # How long a received message stays hidden from other workers while it is handled.
    worker_visibility_timeout_seconds: int = Field(default=60, ge=2, le=43200)
    # Long polling: how long one receive call waits for a message.
    worker_wait_time_seconds: int = Field(default=10, ge=0, le=20)

    @model_validator(mode="after")
    def _check_database(self) -> Settings:
        if self.database_url is None and not (self.db_user and self.db_name):
            raise ValueError("Set DATABASE_URL, or DB_HOST, DB_PORT, DB_USER, DB_PASSWORD and DB_NAME")
        return self

    @property
    def conninfo(self) -> str:
        """The connection string for psycopg. Never log it: it contains the password."""
        if self.database_url is not None:
            return self.database_url.get_secret_value()
        password = self.db_password.get_secret_value() if self.db_password else None
        return make_conninfo(
            host=self.db_host,
            port=self.db_port,
            user=self.db_user,
            password=password,
            dbname=self.db_name,
            connect_timeout=self.db_connect_timeout_seconds,
            application_name="ekam-worker",
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]  # values come from the environment
