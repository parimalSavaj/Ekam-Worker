"""SQL on the sources table. Every change is guarded by the state it expects, so a repeated or late message
can never move a source backwards or change it twice. The schema belongs to the server: the worker never
creates or changes tables; the CHECK rules on sources (status, stage, error_message) are in its migrations."""

from ekam_worker.domain.entities.source import SourceEntity
from ekam_worker.domain.enums.source_stage import SourceStage
from ekam_worker.domain.enums.source_status import SourceStatus
from ekam_worker.domain.enums.source_type import SourceType
from ekam_worker.shared.services.database.pool import Pool


class SourcesRepository:
    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    def find_by_id(self, source_id: str) -> SourceEntity | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                """
                SELECT id::text, knowledge_base_id::text, type, name, status, stage, storage_key
                FROM sources WHERE id = %s
                """,
                (source_id,),
            ).fetchone()
        if row is None:
            return None
        return SourceEntity(
            id=row[0],
            knowledge_base_id=row[1],
            type=SourceType(row[2]),
            name=row[3],
            status=SourceStatus(row[4]),
            stage=None if row[5] is None else SourceStage(row[5]),
            storage_key=row[6],
        )

    def start_stage(self, source_id: str, stage: SourceStage) -> bool:
        with self._pool.connection() as conn:
            cursor = conn.execute(
                """
                UPDATE sources SET status = 'processing', stage = %(stage)s, updated_at = NOW()
                WHERE id = %(id)s
                  AND (
                    (status = 'stored' AND %(stage)s::text = 'extract')
                    OR (status = 'processing' AND stage = %(stage)s)
                  )
                """,
                {"id": source_id, "stage": stage.value},
            )
            return cursor.rowcount == 1

    def mark_ready(self, source_id: str, stage: SourceStage) -> bool:
        with self._pool.connection() as conn:
            cursor = conn.execute(
                """
                UPDATE sources SET status = 'ready', stage = NULL, recovery_attempts = 0, updated_at = NOW()
                WHERE id = %(id)s AND status = 'processing' AND stage = %(stage)s
                """,
                {"id": source_id, "stage": stage.value},
            )
            return cursor.rowcount == 1
