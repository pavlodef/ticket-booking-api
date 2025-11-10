from sqlalchemy.ext.asyncio import AsyncSession

from ..models import IdempotencyKey


class IdempotencyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, key: str) -> IdempotencyKey | None:
        return await self.session.get(IdempotencyKey, key)

    async def add(
        self, key: str, booking_id: int, status_code: int, response_body: str
    ) -> IdempotencyKey:
        record = IdempotencyKey(
            key=key,
            booking_id=booking_id,
            status_code=status_code,
            response_body=response_body,
        )
        self.session.add(record)
        await self.session.flush()
        return record
