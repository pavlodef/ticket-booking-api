from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..enums import BookingStatus
from ..models import Booking


class BookingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, event_id: int, user_id: str, expires_at: datetime) -> Booking:
        booking = Booking(
            event_id=event_id,
            user_id=user_id,
            status=BookingStatus.HELD,
            expires_at=expires_at,
        )
        self.session.add(booking)
        await self.session.flush()
        return booking

    async def get(self, booking_id: int) -> Booking | None:
        return await self.session.get(Booking, booking_id)

    async def mark_paid(self, booking_id: int, now: datetime) -> bool:
        """Flip HELD -> PAID, but only if the hold is still valid.

        The status and expiry checks live in the WHERE clause so the
        transition is atomic against the expiration worker: we can never pay a
        booking that was canceled a moment ago. Returns True when the row was
        actually updated.
        """
        result = await self.session.execute(
            update(Booking)
            .where(
                Booking.id == booking_id,
                Booking.status == BookingStatus.HELD,
                Booking.expires_at > now,
            )
            .values(status=BookingStatus.PAID)
        )
        return result.rowcount == 1

    async def cancel_if_held(self, booking_id: int) -> bool:
        """Mark a still-held booking as CANCELED. Returns True if it changed.

        Guarding on the HELD status means a booking that got paid between the
        worker's scan and this update is left untouched (and its ticket is not
        wrongly released).
        """
        result = await self.session.execute(
            update(Booking)
            .where(Booking.id == booking_id, Booking.status == BookingStatus.HELD)
            .values(status=BookingStatus.CANCELED)
        )
        return result.rowcount == 1

    async def find_expired_held(self, now: datetime) -> Sequence[Booking]:
        result = await self.session.execute(
            select(Booking).where(
                Booking.status == BookingStatus.HELD,
                Booking.expires_at <= now,
            )
        )
        return result.scalars().all()
