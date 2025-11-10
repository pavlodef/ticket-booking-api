from datetime import timedelta

from sqlalchemy import update

from app.enums import BookingStatus
from app.models import Booking
from app.time_utils import utcnow
from app.workers.expiration import ExpirationWorker

from .conftest import create_event


async def _expire_booking(session_factory, booking_id: int) -> None:
    """Backdate the hold so the worker treats it as expired."""
    async with session_factory() as session:
        await session.execute(
            update(Booking)
            .where(Booking.id == booking_id)
            .values(expires_at=utcnow() - timedelta(minutes=1))
        )
        await session.commit()


async def test_expired_hold_is_canceled_and_ticket_released(client, session_factory):
    event_id = await create_event(client, total_tickets=1)
    booking_id = (await client.post(f"/events/{event_id}/book", json={"user_id": "u1"})).json()[
        "booking_id"
    ]

    # Pool drained by the hold.
    assert (await client.get("/events")).json()[0]["available_tickets"] == 0

    await _expire_booking(session_factory, booking_id)

    released = await ExpirationWorker(session_factory, interval_seconds=60).sweep_once()
    assert released == 1

    # Ticket is back, and someone else can grab it.
    assert (await client.get("/events")).json()[0]["available_tickets"] == 1
    retry = await client.post(f"/events/{event_id}/book", json={"user_id": "u2"})
    assert retry.status_code == 201


async def test_sweep_leaves_active_holds_untouched(client, session_factory):
    event_id = await create_event(client, total_tickets=2)
    await client.post(f"/events/{event_id}/book", json={"user_id": "u1"})

    released = await ExpirationWorker(session_factory, interval_seconds=60).sweep_once()
    assert released == 0
    assert (await client.get("/events")).json()[0]["available_tickets"] == 1


async def test_paid_booking_is_not_released_even_if_expired(client, session_factory):
    event_id = await create_event(client, total_tickets=1)
    booking_id = (await client.post(f"/events/{event_id}/book", json={"user_id": "u1"})).json()[
        "booking_id"
    ]
    await client.post(
        f"/bookings/{booking_id}/pay",
        json={"card_token": "tok_123"},
        headers={"Idempotency-Key": "k1"},
    )

    # Even if the timestamp is in the past, a PAID booking must keep its ticket.
    await _expire_booking(session_factory, booking_id)
    released = await ExpirationWorker(session_factory, interval_seconds=60).sweep_once()

    assert released == 0
    assert (await client.get("/events")).json()[0]["available_tickets"] == 0
    async with session_factory() as session:
        booking = await session.get(Booking, booking_id)
        assert booking.status == BookingStatus.PAID
