# Ticket Booking API

A small ticketing backend built around the one rule that makes this domain
interesting: a ticket is *held* for 15 minutes when a user starts a booking,
and the hold is either confirmed by payment or automatically released.

Built with FastAPI, async SQLAlchemy and SQLite (the only data store).

## Endpoints

| Method | Path                        | Purpose                                   |
| ------ | --------------------------- | ----------------------------------------- |
| POST   | `/events`                   | Create an event                           |
| GET    | `/events`                   | List events (paginated, includes `available_tickets`) |
| GET    | `/events/{event_id}`        | Fetch a single event                      |
| POST   | `/events/{event_id}/book`   | Hold one ticket, returns `booking_id`     |
| GET    | `/bookings/{booking_id}`    | Fetch a booking and its current status    |
| POST   | `/bookings/{booking_id}/pay`| Pay for a held booking (idempotent)       |
| GET    | `/health`                   | Liveness check                            |

`POST /bookings/{booking_id}/pay` requires an `Idempotency-Key` header.
`GET /events` accepts `limit` (1–200, default 50) and `offset` query params.

Interactive docs are served at `/docs` once the app is running.

## Running it

### Docker (single command)

```bash
docker-compose up --build
```

The API is then available on http://localhost:8000.

### Locally

```bash
make install        # installs runtime + dev dependencies
make run            # uvicorn with --reload on :8000
```

### Tests and lint

```bash
make test           # pytest
make lint           # ruff
```

## A quick walk through the flow

```bash
# Create an event with 2 tickets
curl -s -X POST localhost:8000/events \
  -H 'content-type: application/json' \
  -d '{"title":"Concert","date":"2030-01-01T20:00:00","total_tickets":2,"ticket_price":"49.99"}'

# Hold one (note the booking_id in the response)
curl -s -X POST localhost:8000/events/1/book \
  -H 'content-type: application/json' -d '{"user_id":"alice"}'

# Pay for it — retrying with the same key is safe
curl -s -X POST localhost:8000/bookings/1/pay \
  -H 'content-type: application/json' \
  -H 'Idempotency-Key: 6f1c-...' \
  -d '{"card_token":"tok_123"}'
```

## Architecture

The code is split into the layers the task asks for, so each one has a single
responsibility and the boundaries are easy to test in isolation:

```
routers/        HTTP surface: parse requests, call a service, shape responses
services/       business rules (hold, pay, expire) and transaction boundaries
repositories/   all SQL lives here; the rest of the app never writes a query
workers/        the background expiration sweep
models / schemas / exceptions    ORM tables, API contracts, domain errors
```

Routers never touch the ORM directly and repositories never raise HTTP errors.
Domain errors (`SoldOutError`, `HoldExpiredError`, …) carry the status code they
map to, and one exception handler in `main.py` turns them into JSON responses,
so the HTTP status codes (404, 409, …) stay in one place.

Because every query goes through a repository, swapping SQLite for PostgreSQL
is a localised change: only `EventRepository.reserve_one` would change to take a
`SELECT ... FOR UPDATE` row lock, and nothing in the services or routers moves.

## Concurrency — preventing overbooking

The classic failure here is "1 ticket left, 100 buyers, everyone wins". The fix
is to never read-then-write the counter in two steps. The reservation is a
single conditional statement:

```sql
UPDATE events
   SET available_tickets = available_tickets - 1
 WHERE id = :id AND available_tickets > 0
```

If it updates a row, the caller got a ticket; if it updates zero rows, the event
was sold out. The check and the decrement are one atomic operation, so the
count can never go negative no matter how the requests interleave. SQLite
serialises writers, which guarantees the `WHERE` guard is evaluated against
committed state. The reservation and the `HELD` booking insert share one
transaction, so if anything fails the decrement rolls back too.

To keep SQLite well-behaved under concurrent writes the connection is opened
with `journal_mode=WAL` and a `busy_timeout`, so a writer waits for the lock
instead of failing with "database is locked". `test_concurrency.py` fires 100
simultaneous bookings at a 1-ticket event and asserts exactly one `201` and 99
`409`s.

## Idempotency — paying exactly once

`POST /pay` takes an `Idempotency-Key`. The first time a key is seen the payment
is processed and the full response is stored against that key. Any later request
with the same key short-circuits and replays the stored response — the booking
is never charged twice, and a dropped connection followed by a retry is safe.

Two safeguards back this up:

- The `HELD -> PAID` transition is itself a conditional `UPDATE` (only a still-held,
  non-expired booking flips), so it's atomic against the expiration worker.
- The idempotency key is a primary key. If two identical requests race past the
  initial lookup, the second hits a unique-constraint violation, rolls back, and
  replays the first one's stored result instead of charging again.

Reusing one key for a *different* booking is rejected with a `409` rather than
silently returning the wrong response.

## Hold expiration

`workers/expiration.py` runs an asyncio task (started in the app lifespan) that
wakes every `SWEEP_INTERVAL_SECONDS`. It finds `HELD` bookings past their
`expires_at`, flips them to `CANCELED`, and returns each ticket to the pool. The
cancel is guarded on the `HELD` status, so a booking that was paid in the gap
between the scan and the update keeps its ticket. The sweep logic is a separate
method from the loop, which lets the tests run it deterministically instead of
waiting on a timer.

## Configuration

All settings have sensible defaults and can be overridden via environment
variables (see `.env.example`):

- `DATABASE_URL` — SQLAlchemy async URL (default `sqlite+aiosqlite:///./tickets.db`)
- `HOLD_DURATION_MINUTES` — hold window, default `15`
- `SWEEP_INTERVAL_SECONDS` — expiration sweep cadence, default `60`

## Beyond the brief

A few extras were added because they make the service nicer to operate without
expanding the scope:

- **Read endpoints** — `GET /events/{id}` and `GET /bookings/{id}` so a client
  can poll a booking and see whether the hold is still `HELD`, became `PAID`, or
  was `CANCELED`.
- **Pagination** on `GET /events` (`limit` / `offset`).
- **Request correlation** — middleware echoes/mints an `X-Request-ID` and adds
  an `X-Process-Time-Ms` header, and logs method, path, status and latency per
  request.
- **Hardened container** — runs as a non-root user and ships a `HEALTHCHECK`
  (mirrored in `docker-compose.yml`).
- **CI** — also checks formatting (`ruff format --check`) and reports test
  coverage (Cobertura), surfaced in the GitLab merge-request UI.

## Notes and trade-offs

- `available_tickets` is a denormalised counter on the event rather than a
  `COUNT(*)` over bookings. It makes the atomic reservation above possible and
  keeps the list endpoint O(1); the worker keeps it in sync on expiry.
- Money is stored as `NUMERIC(10,2)` / `Decimal`, not float.
- Payment is mocked: the `card_token` is accepted but no gateway is called. The
  call site is marked so it's obvious where a real charge would go.
```
