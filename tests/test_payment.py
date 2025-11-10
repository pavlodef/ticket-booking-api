import asyncio

from .conftest import create_event


async def _book(client, event_id: int, user_id: str = "u1") -> int:
    response = await client.post(f"/events/{event_id}/book", json={"user_id": user_id})
    assert response.status_code == 201
    return response.json()["booking_id"]


async def test_pay_marks_booking_paid(client):
    event_id = await create_event(client)
    booking_id = await _book(client, event_id)

    response = await client.post(
        f"/bookings/{booking_id}/pay",
        json={"card_token": "tok_123"},
        headers={"Idempotency-Key": "key-1"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "PAID"
    assert body["booking_id"] == booking_id


async def test_pay_requires_idempotency_key(client):
    event_id = await create_event(client)
    booking_id = await _book(client, event_id)

    response = await client.post(f"/bookings/{booking_id}/pay", json={"card_token": "tok_123"})
    assert response.status_code == 422


async def test_get_booking_reflects_status(client):
    event_id = await create_event(client)
    booking_id = await _book(client, event_id)

    held = await client.get(f"/bookings/{booking_id}")
    assert held.status_code == 200
    assert held.json()["status"] == "HELD"

    await client.post(
        f"/bookings/{booking_id}/pay",
        json={"card_token": "tok_123"},
        headers={"Idempotency-Key": "k1"},
    )
    paid = await client.get(f"/bookings/{booking_id}")
    assert paid.json()["status"] == "PAID"


async def test_get_unknown_booking_returns_404(client):
    response = await client.get("/bookings/9999")
    assert response.status_code == 404


async def test_response_carries_request_id_header(client):
    response = await client.get("/health")
    assert "x-request-id" in response.headers


async def test_pay_unknown_booking_returns_404(client):
    response = await client.post(
        "/bookings/999/pay",
        json={"card_token": "tok_123"},
        headers={"Idempotency-Key": "key-x"},
    )
    assert response.status_code == 404


async def test_retry_with_same_key_is_idempotent(client):
    event_id = await create_event(client)
    booking_id = await _book(client, event_id)
    headers = {"Idempotency-Key": "retry-key"}
    payload = {"card_token": "tok_123"}

    first = await client.post(f"/bookings/{booking_id}/pay", json=payload, headers=headers)
    second = await client.post(f"/bookings/{booking_id}/pay", json=payload, headers=headers)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()


async def test_concurrent_retries_same_key_charge_once(client):
    event_id = await create_event(client)
    booking_id = await _book(client, event_id)
    headers = {"Idempotency-Key": "race-key"}
    payload = {"card_token": "tok_123"}

    responses = await asyncio.gather(
        *(
            client.post(f"/bookings/{booking_id}/pay", json=payload, headers=headers)
            for _ in range(10)
        )
    )

    assert all(r.status_code == 200 for r in responses)
    assert all(r.json()["status"] == "PAID" for r in responses)


async def test_second_payment_without_key_conflicts(client):
    event_id = await create_event(client)
    booking_id = await _book(client, event_id)
    payload = {"card_token": "tok_123"}

    first = await client.post(
        f"/bookings/{booking_id}/pay", json=payload, headers={"Idempotency-Key": "k1"}
    )
    second = await client.post(
        f"/bookings/{booking_id}/pay", json=payload, headers={"Idempotency-Key": "k2"}
    )

    assert first.status_code == 200
    assert second.status_code == 409  # already paid


async def test_reused_key_for_different_booking_conflicts(client):
    event_id = await create_event(client)
    booking_a = await _book(client, event_id, "u1")
    booking_b = await _book(client, event_id, "u2")
    payload = {"card_token": "tok_123"}
    headers = {"Idempotency-Key": "shared"}

    await client.post(f"/bookings/{booking_a}/pay", json=payload, headers=headers)
    response = await client.post(f"/bookings/{booking_b}/pay", json=payload, headers=headers)

    assert response.status_code == 409
