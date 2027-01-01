"""The PostgreSQL connection pool. The schema belongs to the server: the worker never migrates."""

from psycopg import Connection
from psycopg.rows import TupleRow
from psycopg_pool import ConnectionPool

from ekam_worker.shared.config.settings import Settings

type Pool = ConnectionPool[Connection[TupleRow]]


def create_pool(settings: Settings) -> Pool:
    """Opens a pool and waits until the first connection works, so a wrong setting fails at start."""
    pool: Pool = ConnectionPool(
        settings.conninfo,
        min_size=1,
        max_size=settings.db_pool_max,
        open=False,
        name="ekam-worker",
        # A connection whose server went away is replaced instead of failing the next query.
        check=ConnectionPool.check_connection,
    )
    pool.open(wait=True, timeout=settings.db_connect_timeout_seconds * 3)
    return pool
