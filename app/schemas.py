from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from .enums import BookingStatus


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    date: datetime
    total_tickets: int = Field(gt=0)
    ticket_price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    date: datetime
    total_tickets: int
    available_tickets: int
    ticket_price: Decimal


class BookingCreate(BaseModel):
    user_id: str = Field(min_length=1, max_length=255)


class BookingCreated(BaseModel):
    booking_id: int
    event_id: int
    status: BookingStatus
    expires_at: datetime


class BookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int
    user_id: str
    status: BookingStatus
    expires_at: datetime
    created_at: datetime


class PaymentRequest(BaseModel):
    card_token: str = Field(min_length=1)


class PaymentResult(BaseModel):
    booking_id: int
    event_id: int
    user_id: str
    status: BookingStatus
