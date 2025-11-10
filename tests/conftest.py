from collections.abc import AsyncIterator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import configure_sqlite, get_session
from app.main import app
from app.models import Base


@pytest_asyncio.fixture
async def session_factory(tmp_path) -> AsyncIterator[async_sessionmaker]:
    # A real file (not :memory:) so every connection opened by concurrent
    # requests sees the same database, just like production.
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    engine = create_async_engine(db_url)
    configure_sqlite(engine)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()


@pytest_asyncio.fixture
async def client(session_factory) -> AsyncIterator[AsyncClient]:
    async def override_get_session():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def create_event(client: AsyncClient, total_tickets: int = 10) -> int:
    response = await client.post(
        "/events",
        json={
            "title": "Concert",
            "date": "2030-01-01T20:00:00",
            "total_tickets": total_tickets,
            "ticket_price": "49.99",
        },
    )
    assert response.status_code == 201
    return response.json()["id"]
