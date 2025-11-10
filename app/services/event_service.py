from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from ..exceptions import NotFoundError
from ..models import Event
from ..repositories.event_repository import EventRepository
from ..schemas import EventCreate


class EventService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.events = EventRepository(session)

    async def create_event(self, payload: EventCreate) -> Event:
        event = await self.events.add(
            title=payload.title,
            date=payload.date,
            total_tickets=payload.total_tickets,
            ticket_price=payload.ticket_price,
        )
        await self.session.commit()
        await self.session.refresh(event)
        return event

    async def list_events(self, limit: int, offset: int) -> Sequence[Event]:
        return await self.events.list_all(limit=limit, offset=offset)

    async def get_event(self, event_id: int) -> Event:
        event = await self.events.get(event_id)
        if event is None:
            raise NotFoundError("Event not found")
        return event
