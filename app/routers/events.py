from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_session
from ..schemas import BookingCreate, BookingCreated, EventCreate, EventRead
from ..services.booking_service import BookingService
from ..services.event_service import EventService

router = APIRouter(tags=["events"])


@router.post("/events", response_model=EventRead, status_code=status.HTTP_201_CREATED)
async def create_event(
    payload: EventCreate, session: AsyncSession = Depends(get_session)
) -> EventRead:
    event = await EventService(session).create_event(payload)
    return EventRead.model_validate(event)


@router.get("/events", response_model=list[EventRead])
async def list_events(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> list[EventRead]:
    events = await EventService(session).list_events(limit=limit, offset=offset)
    return [EventRead.model_validate(e) for e in events]


@router.get("/events/{event_id}", response_model=EventRead)
async def get_event(event_id: int, session: AsyncSession = Depends(get_session)) -> EventRead:
    event = await EventService(session).get_event(event_id)
    return EventRead.model_validate(event)


@router.post(
    "/events/{event_id}/book",
    response_model=BookingCreated,
    status_code=status.HTTP_201_CREATED,
)
async def book_ticket(
    event_id: int,
    payload: BookingCreate,
    session: AsyncSession = Depends(get_session),
) -> BookingCreated:
    booking = await BookingService(session).hold_ticket(event_id, payload.user_id)
    return BookingCreated(
        booking_id=booking.id,
        event_id=booking.event_id,
        status=booking.status,
        expires_at=booking.expires_at,
    )
