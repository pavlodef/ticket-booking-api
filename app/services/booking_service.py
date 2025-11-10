from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..exceptions import NotFoundError, SoldOutError
from ..models import Booking
from ..repositories.booking_repository import BookingRepository
from ..repositories.event_repository import EventRepository
from ..time_utils import utcnow


class BookingService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.events = EventRepository(session)
        self.bookings = BookingRepository(session)

    async def hold_ticket(self, event_id: int, user_id: str) -> Booking:
        event = await self.events.get(event_id)
        if event is None:
            raise NotFoundError("Event not found")

        # Claim a ticket first. If this returns False the event is sold out and
        # we never create a dangling HELD booking. Reserve + insert share one
        # transaction, so a failure anywhere rolls the decrement back.
        if not await self.events.reserve_one(event_id):
            raise SoldOutError()

        hold_minutes = get_settings().hold_duration_minutes
        booking = await self.bookings.add(
            event_id=event_id,
            user_id=user_id,
            expires_at=utcnow() + timedelta(minutes=hold_minutes),
        )
        await self.session.commit()
        await self.session.refresh(booking)
        return booking

    async def get_booking(self, booking_id: int) -> Booking:
        booking = await self.bookings.get(booking_id)
        if booking is None:
            raise NotFoundError("Booking not found")
        return booking
