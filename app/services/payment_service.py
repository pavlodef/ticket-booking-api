import json

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..enums import BookingStatus
from ..exceptions import (
    AlreadyPaidError,
    HoldExpiredError,
    IdempotencyConflictError,
    NotFoundError,
)
from ..repositories.booking_repository import BookingRepository
from ..repositories.idempotency_repository import IdempotencyRepository
from ..schemas import PaymentRequest, PaymentResult
from ..time_utils import utcnow


class PaymentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.bookings = BookingRepository(session)
        self.idempotency = IdempotencyRepository(session)

    async def pay(
        self, booking_id: int, idempotency_key: str, payment: PaymentRequest
    ) -> PaymentResult:
        # 1. Replay: if we've seen this key, return the stored result and do no
        #    work. This is what makes a retried request safe.
        replay = await self._replay_if_seen(idempotency_key, booking_id)
        if replay is not None:
            return replay

        booking = await self.bookings.get(booking_id)
        if booking is None:
            raise NotFoundError("Booking not found")

        # The card_token is "charged" here in a real system; we just record
        # that the booking is paid. Reading it keeps linters happy and mirrors
        # where the gateway call would live.
        _ = payment.card_token

        # 2. Atomic HELD -> PAID. If it fails we inspect why and translate to a
        #    precise status code instead of a generic 409.
        if not await self.bookings.mark_paid(booking_id, now=utcnow()):
            # Drop our transaction snapshot before re-reading, so we see any
            # state another request committed in the meantime.
            await self.session.rollback()
            booking = await self.bookings.get(booking_id)
            if booking is not None and booking.status == BookingStatus.PAID:
                # A concurrent retry with *our* key may have just won the race
                # and already stored the result — replay it instead of 409ing.
                replay = await self._replay_if_seen(idempotency_key, booking_id)
                if replay is not None:
                    return replay
                raise AlreadyPaidError()
            raise HoldExpiredError()

        result = PaymentResult(
            booking_id=booking.id,
            event_id=booking.event_id,
            user_id=booking.user_id,
            status=BookingStatus.PAID,
        )

        # 3. Persist the result against the key so future retries replay it.
        #    The unique key column is the backstop for two identical requests
        #    that race past step 1 before either commits.
        try:
            await self.idempotency.add(
                key=idempotency_key,
                booking_id=booking_id,
                status_code=200,
                response_body=result.model_dump_json(),
            )
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            replay = await self._replay_if_seen(idempotency_key, booking_id)
            if replay is not None:
                return replay
            raise

        return result

    async def _replay_if_seen(self, idempotency_key: str, booking_id: int) -> PaymentResult | None:
        record = await self.idempotency.get(idempotency_key)
        if record is None:
            return None
        if record.booking_id != booking_id:
            # Same key, different booking — reusing a key like this is a client
            # bug we must surface rather than silently mishandle.
            raise IdempotencyConflictError()
        return PaymentResult(**json.loads(record.response_body))
