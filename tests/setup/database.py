"""Test database: PostgreSQL 17 with the server's migrations, and small helpers to arrange and read rows.

The schema belongs to the server. The tests apply the server's migration files, so a column the worker
expects but the server does not have fails here. Set EKAM_SERVER_MIGRATIONS to use another folder;
by default it is ../server/migrations, the server submodule next to this repository.
"""

import os
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import psycopg
from testcontainers.community.postgres import PostgresContainer

from ekam_worker.shared.services.database.pool import Pool

POSTGRES_IMAGE = "postgres:17"
MIGRATIONS = Path(
    os.environ.get("EKAM_SERVER_MIGRATIONS", Path(__file__).resolve().parents[3] / "server" / "migrations")
)


def apply_migrations(url: str) -> None:
    files = sorted(MIGRATIONS.glob("[0-9]*_*.sql"))
    if not files:
        raise RuntimeError(f"No server migrations found in {MIGRATIONS}. Set EKAM_SERVER_MIGRATIONS.")
    with psycopg.connect(url) as conn:
        for file in files:
            conn.execute(file.read_text(encoding="utf-8"))  # pyright: ignore[reportArgumentType, reportCallIssue]
        conn.commit()


@contextmanager
def start_database() -> Generator[str]:
    """Starts PostgreSQL, applies the migrations and yields its connection URL."""
    with PostgresContainer(POSTGRES_IMAGE, driver=None) as container:
        url = container.get_connection_url()
        apply_migrations(url)
        yield url


@dataclass(frozen=True)
class SourceRow:
    status: str
    stage: str | None
    error_message: str | None
    recovery_attempts: int
    updated_at: datetime


@dataclass(frozen=True)
class Seeded:
    user_id: str
    knowledge_base_id: str


class TestDb:
    """Arranges and reads rows directly, like the server's tests. One user, workspace and knowledge base."""

    __test__ = False  # not a test class, despite the name

    def __init__(self, pool: Pool, seeded: Seeded) -> None:
        self.pool = pool
        self.seeded = seeded

    @classmethod
    def seed(cls, pool: Pool) -> TestDb:
        user_id, workspace_id, knowledge_base_id = (str(uuid.uuid4()) for _ in range(3))
        with pool.connection() as conn:
            conn.execute(
                "INSERT INTO users (id, name, email) VALUES (%s, 'Test', %s)", (user_id, f"{user_id}@test.ekam")
            )
            conn.execute("INSERT INTO workspaces (id, owner_id, name) VALUES (%s, %s, 'W')", (workspace_id, user_id))
            conn.execute(
                "INSERT INTO knowledge_bases (id, workspace_id, name) VALUES (%s, %s, 'K')",
                (knowledge_base_id, workspace_id),
            )
        return cls(pool, Seeded(user_id=user_id, knowledge_base_id=knowledge_base_id))

    def clean(self) -> None:
        """Removes the user; cascades to the workspace, the knowledge base and its sources."""
        with self.pool.connection() as conn:
            conn.execute("DELETE FROM users WHERE id = %s", (self.seeded.user_id,))

    def add_source(
        self,
        status: str = "stored",
        name: str = "https://example.com",
        stage: str | None = None,
        error_message: str | None = None,
        recovery_attempts: int = 0,
        type: str = "web_page",
        size_bytes: int = 0,
    ) -> str:
        """A web page by default. A file (type pdf or text_file) gets the key the server would give it,
        see storage_key(); the test puts the file there itself."""
        source_id = str(uuid.uuid7())
        is_file = type != "web_page"
        with self.pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO sources (
                  id, knowledge_base_id, type, name, url, storage_key, size_bytes, content_type,
                  status, stage, error_message, recovery_attempts
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    source_id,
                    self.seeded.knowledge_base_id,
                    type,
                    name,
                    None if is_file else "https://example.com",
                    self.storage_key(source_id) if is_file else None,
                    size_bytes if is_file else None,
                    ("application/pdf" if type == "pdf" else "text/plain") if is_file else None,
                    status,
                    stage,
                    error_message,
                    recovery_attempts,
                ),
            )
        return source_id

    def storage_key(self, source_id: str) -> str:
        """The permanent key the server uses (SourceStorageKeyMapper.permanent in the server)."""
        return f"knowledge-bases/{self.seeded.knowledge_base_id}/sources/{source_id}"

    def pages(self, source_id: str) -> list[tuple[int, str, int]]:
        """(page_number, text, char_count) of the source's pages, in order."""
        with self.pool.connection() as conn:
            rows = conn.execute(
                "SELECT page_number, text, char_count FROM source_pages WHERE source_id = %s ORDER BY page_number",
                (source_id,),
            ).fetchall()
        return [(row[0], row[1], row[2]) for row in rows]

    def source(self, source_id: str) -> SourceRow | None:
        with self.pool.connection() as conn:
            row = conn.execute(
                "SELECT status, stage, error_message, recovery_attempts, updated_at FROM sources WHERE id = %s",
                (source_id,),
            ).fetchone()
        if row is None:
            return None
        return SourceRow(status=row[0], stage=row[1], error_message=row[2], recovery_attempts=row[3], updated_at=row[4])

    def status(self, source_id: str) -> str | None:
        with self.pool.connection() as conn:
            row = conn.execute("SELECT status FROM sources WHERE id = %s", (source_id,)).fetchone()
        return None if row is None else str(row[0])

    def delete_source(self, source_id: str) -> None:
        with self.pool.connection() as conn:
            conn.execute("DELETE FROM sources WHERE id = %s", (source_id,))
