from collections.abc import AsyncIterator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .config import get_settings


def configure_sqlite(engine: AsyncEngine) -> None:
    """Apply the pragmas that make SQLite usable under concurrent writes.

    - WAL lets readers run while a writer holds the lock.
    - busy_timeout makes a writer wait for the lock instead of immediately
      failing with "database is locked", which matters when many /book
      requests land at once.
    - foreign_keys enforces our FK constraints (off by default in SQLite).
    """

    @event.listens_for(engine.sync_engine, "connect")
    def _set_pragmas(dbapi_connection, _connection_record):  # noqa: ANN001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


engine = create_async_engine(get_settings().database_url)
configure_sqlite(engine)

SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionFactory() as session:
        yield session
