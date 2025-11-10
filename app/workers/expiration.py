import asyncio
import logging

from sqlalchemy.ext.asyncio import async_sessionmaker

from ..repositories.booking_repository import BookingRepository
from ..repositories.event_repository import EventRepository
from ..time_utils import utcnow

logger = logging.getLogger(__name__)


class ExpirationWorker:
    """Periodically releases tickets whose 15-minute hold has lapsed.

    Implemented as a plain asyncio task so the app keeps a single process and a
    single data store — no Celery/Redis, as required. The sweep logic is split
    out from the loop so tests can drive it deterministically.
    """

    def __init__(self, session_factory: async_sessionmaker, interval_seconds: int) -> None:
        self._session_factory = session_factory
        self._interval = interval_seconds

    async def run_forever(self) -> None:
        while True:
            await asyncio.sleep(self._interval)
            try:
                released = await self.sweep_once()
                if released:
                    logger.info("Released %d expired holds", released)
            except Exception:  # noqa: BLE001 - keep the loop alive on any error
                logger.exception("Expiration sweep failed")

    async def sweep_once(self) -> int:
        """Cancel every expired hold and return its ticket. Returns the count."""
        released = 0
        async with self._session_factory() as session:
            bookings = BookingRepository(session)
            events = EventRepository(session)
            for booking in await bookings.find_expired_held(utcnow()):
                # cancel_if_held guards against a payment that snuck in between
                # the scan and now: only a still-held booking releases a ticket.
                if await bookings.cancel_if_held(booking.id):
                    await events.release_one(booking.event_id)
                    released += 1
            await session.commit()
        return released
