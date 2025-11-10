import asyncio
import logging
import time
from contextlib import asynccontextmanager, suppress
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import get_settings
from .database import SessionFactory, engine
from .exceptions import DomainError
from .models import Base
from .routers import bookings, events
from .workers.expiration import ExpirationWorker

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    worker = ExpirationWorker(SessionFactory, get_settings().sweep_interval_seconds)
    task = asyncio.create_task(worker.run_forever())

    yield

    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    await engine.dispose()


app = FastAPI(title="Ticket Booking API", lifespan=lifespan)

logger = logging.getLogger("app.request")


@app.middleware("http")
async def request_context(request: Request, call_next):
    """Attach a correlation id and timing to every request.

    Echoes an incoming `X-Request-ID` (or mints one) so a client can trace a
    call across logs, and records latency — small things that make the service
    debuggable in production.
    """
    request_id = request.headers.get("X-Request-ID") or uuid4().hex
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.1f}"
    logger.info(
        "%s %s -> %s (%.1f ms) [%s]",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
        request_id,
    )
    return response


@app.exception_handler(DomainError)
async def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/health", tags=["meta"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(events.router)
app.include_router(bookings.router)
