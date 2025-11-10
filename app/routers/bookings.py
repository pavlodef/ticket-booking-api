from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_session
from ..schemas import BookingRead, PaymentRequest, PaymentResult
from ..services.booking_service import BookingService
from ..services.payment_service import PaymentService

router = APIRouter(tags=["bookings"])


@router.get("/bookings/{booking_id}", response_model=BookingRead)
async def get_booking(booking_id: int, session: AsyncSession = Depends(get_session)) -> BookingRead:
    booking = await BookingService(session).get_booking(booking_id)
    return BookingRead.model_validate(booking)


@router.post("/bookings/{booking_id}/pay", response_model=PaymentResult)
async def pay_booking(
    booking_id: int,
    payload: PaymentRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    session: AsyncSession = Depends(get_session),
) -> PaymentResult:
    return await PaymentService(session).pay(booking_id, idempotency_key, payload)
