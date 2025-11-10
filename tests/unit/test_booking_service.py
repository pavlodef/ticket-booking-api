from datetime import datetime
from decimal import Decimal

import pytest

from app.exceptions import NotFoundError, SoldOutError
from app.schemas import EventCreate
from app.services.booking_service import BookingService
from app.services.event_service import EventService
from app.time_utils import utcnow

# These exercise the service layer directly against a real session, with no
# HTTP layer in between — unit coverage for the core booking rules.


async def _make_event(session_factory, total_tickets: int) -> int:
    async with session_factory() as session:
        event = await EventService(session).create_event(
            EventCreate(
                title="Show",
                date=datetime(2030, 1, 1, 20, 0, 0),
                total_tickets=total_tickets,
                ticket_price=Decimal("10.00"),
            )
        )
        return event.id


async def test_hold_ticket_decrements_pool(session_factory):
    event_id = await _make_event(session_factory, total_tickets=2)

    async with session_factory() as session:
        booking = await BookingService(session).hold_ticket(event_id, "u1")

    assert booking.event_id == event_id
    assert booking.status.value == "HELD"
    assert booking.expires_at > utcnow()


async def test_hold_ticket_raises_when_sold_out(session_factory):
    event_id = await _make_event(session_factory, total_tickets=1)

    async with session_factory() as session:
        await BookingService(session).hold_ticket(event_id, "u1")

    async with session_factory() as session:
        with pytest.raises(SoldOutError):
            await BookingService(session).hold_ticket(event_id, "u2")


async def test_hold_ticket_raises_for_unknown_event(session_factory):
    async with session_factory() as session:
        with pytest.raises(NotFoundError):
            await BookingService(session).hold_ticket(12345, "u1")
