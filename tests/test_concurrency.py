import asyncio

from .conftest import create_event


async def test_no_overbooking_under_concurrent_load(client):
    """1 ticket, 100 simultaneous buyers -> exactly one winner."""
    event_id = await create_event(client, total_tickets=1)

    responses = await asyncio.gather(
        *(client.post(f"/events/{event_id}/book", json={"user_id": f"u{i}"}) for i in range(100))
    )

    statuses = [r.status_code for r in responses]
    assert statuses.count(201) == 1
    assert statuses.count(409) == 99

    # The pool must end up empty, never negative.
    event = (await client.get("/events")).json()[0]
    assert event["available_tickets"] == 0


async def test_concurrent_load_respects_limited_stock(client):
    """5 tickets, 50 buyers -> exactly five winners and an empty pool."""
    event_id = await create_event(client, total_tickets=5)

    responses = await asyncio.gather(
        *(client.post(f"/events/{event_id}/book", json={"user_id": f"u{i}"}) for i in range(50))
    )

    statuses = [r.status_code for r in responses]
    assert statuses.count(201) == 5
    assert statuses.count(409) == 45

    event = (await client.get("/events")).json()[0]
    assert event["available_tickets"] == 0
