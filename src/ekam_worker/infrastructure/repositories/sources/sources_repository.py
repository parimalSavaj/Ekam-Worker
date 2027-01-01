"""SQL on the sources table. Piece W1 only reads; guarded status changes come in W2.
The schema belongs to the server: the worker never creates or changes tables."""

from ekam_worker.domain.entities.source import SourceEntity
from ekam_worker.domain.enums.source_status import SourceStatus
from ekam_worker.domain.enums.source_type import SourceType
from ekam_worker.shared.services.database.pool import Pool


class SourcesRepository:
    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    def find_by_id(self, source_id: str) -> SourceEntity | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT id::text, knowledge_base_id::text, type, name, status FROM sources WHERE id = %s",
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
        )
