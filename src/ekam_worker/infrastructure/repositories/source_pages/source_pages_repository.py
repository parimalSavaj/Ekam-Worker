"""SQL on the source_pages table (created by the server's migrations, like every table).

Pages are saved in batches of BATCH_SIZE, each its own short transaction, so nothing is held open while
the file downloads. Each batch first locks the source row (FOR KEY SHARE, which a DELETE waits for), so a
source deleted meanwhile is noticed instead of failing on the foreign key. Batches upsert on
(source_id, page_number); at the end, pages numbered past the last one (left by an earlier, longer run)
are deleted. Running it twice therefore leaves one copy. A run cut off halfway leaves its first pages,
which the next run overwrites; later stages only read pages once the source is past extract."""

import uuid
from collections.abc import Iterable

from psycopg import Connection
from psycopg.rows import TupleRow

from ekam_worker.shared.services.database.pool import Pool

BATCH_SIZE = 20


class SourceGoneError(Exception):
    pass


class SourcePagesRepository:
    def __init__(self, pool: Pool, batch_size: int = BATCH_SIZE) -> None:
        self._pool = pool
        self._batch_size = batch_size

    def replace_pages(self, source_id: str, pages: Iterable[str]) -> int | None:
        batch: list[tuple[int, str]] = []
        count = 0
        try:
            for text in pages:
                count += 1
                batch.append((count, text))
                if len(batch) == self._batch_size:
                    self._save(source_id, batch)
                    batch = []
            self._save(source_id, batch)
            self._delete_after(source_id, count)
        except SourceGoneError:
            return None
        return count

    def _save(self, source_id: str, batch: list[tuple[int, str]]) -> None:
        if not batch:
            return
        with self._pool.connection() as conn, conn.transaction():
            _lock_source(conn, source_id)
            with conn.cursor() as cursor:
                cursor.executemany(
                    """
                    INSERT INTO source_pages (id, source_id, page_number, text, char_count)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (source_id, page_number)
                    DO UPDATE SET text = EXCLUDED.text, char_count = EXCLUDED.char_count, created_at = NOW()
                    """,
                    [(str(uuid.uuid7()), source_id, number, text, len(text)) for number, text in batch],
                )

    def _delete_after(self, source_id: str, last_page_number: int) -> None:
        with self._pool.connection() as conn, conn.transaction():
            _lock_source(conn, source_id)
            conn.execute(
                "DELETE FROM source_pages WHERE source_id = %s AND page_number > %s", (source_id, last_page_number)
            )


def _lock_source(conn: Connection[TupleRow], source_id: str) -> None:
    if conn.execute("SELECT 1 FROM sources WHERE id = %s FOR KEY SHARE", (source_id,)).fetchone() is None:
        raise SourceGoneError(source_id)
