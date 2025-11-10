from .conftest import create_event


async def test_create_event_returns_full_pool_available(client):
    response = await client.post(
        "/events",
        json={
            "title": "Launch Party",
            "date": "2031-06-15T19:30:00",
            "total_tickets": 50,
            "ticket_price": "120.00",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["total_tickets"] == 50
    assert body["available_tickets"] == 50
    assert body["ticket_price"] == "120.00"


async def test_create_event_rejects_non_positive_tickets(client):
    response = await client.post(
        "/events",
        json={
            "title": "Bad",
            "date": "2031-06-15T19:30:00",
            "total_tickets": 0,
            "ticket_price": "10.00",
        },
    )
    assert response.status_code == 422


async def test_list_events_reflects_available_after_booking(client):
    event_id = await create_event(client, total_tickets=3)
    await client.post(f"/events/{event_id}/book", json={"user_id": "u1"})

    response = await client.get("/events")
    assert response.status_code == 200
    event = next(e for e in response.json() if e["id"] == event_id)
    assert event["total_tickets"] == 3
    assert event["available_tickets"] == 2


async def test_book_unknown_event_returns_404(client):
    response = await client.post("/events/999/book", json={"user_id": "u1"})
    assert response.status_code == 404


async def test_booking_sold_out_returns_409(client):
    event_id = await create_event(client, total_tickets=1)
    first = await client.post(f"/events/{event_id}/book", json={"user_id": "u1"})
    second = await client.post(f"/events/{event_id}/book", json={"user_id": "u2"})
    assert first.status_code == 201
    assert second.status_code == 409


async def test_get_single_event(client):
    event_id = await create_event(client, total_tickets=4)
    response = await client.get(f"/events/{event_id}")
    assert response.status_code == 200
    assert response.json()["id"] == event_id


async def test_get_unknown_event_returns_404(client):
    response = await client.get("/events/4242")
    assert response.status_code == 404


async def test_list_events_pagination(client):
    for _ in range(3):
        await create_event(client)

    page = await client.get("/events", params={"limit": 2, "offset": 0})
    assert page.status_code == 200
    assert len(page.json()) == 2

    second_page = await client.get("/events", params={"limit": 2, "offset": 2})
    assert len(second_page.json()) == 1
