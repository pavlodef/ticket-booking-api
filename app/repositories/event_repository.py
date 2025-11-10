from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Event


class EventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(
        self, title: str, date: datetime, total_tickets: int, ticket_price: Decimal
    ) -> Event:
        event = Event(
            title=title,
            date=date,
            total_tickets=total_tickets,
            available_tickets=total_tickets,
            ticket_price=ticket_price,
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def get(self, event_id: int) -> Event | None:
        return await self.session.get(Event, event_id)

    async def list_all(self, limit: int, offset: int) -> Sequence[Event]:
        result = await self.session.execute(
            select(Event).order_by(Event.id).limit(limit).offset(offset)
        )
        return result.scalars().all()

    async def reserve_one(self, event_id: int) -> bool:
        """Atomically claim a single ticket.

        The decrement and the "is there stock left" check happen in one
        statement, so two concurrent callers can never both see the last
        ticket. SQLite serialises writers, so the guard in the WHERE clause is
        evaluated against committed state. On PostgreSQL this same statement is
        safe as well; if row-level locking were preferred one would issue a
        `SELECT ... FOR UPDATE` here and decrement in Python — the call site
        does not change.

        Returns True if a ticket was claimed, False if the event was sold out.
        """
        result = await self.session.execute(
            update(Event)
            .where(Event.id == event_id, Event.available_tickets > 0)
            .values(available_tickets=Event.available_tickets - 1)
        )
        return result.rowcount == 1

    async def release_one(self, event_id: int) -> None:
        """Return a ticket to the pool (used when a hold expires)."""
        await self.session.execute(
            update(Event)
            .where(Event.id == event_id)
            .values(available_tickets=Event.available_tickets + 1)
        )
