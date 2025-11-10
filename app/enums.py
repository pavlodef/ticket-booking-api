from enum import Enum


class BookingStatus(str, Enum):
    HELD = "HELD"
    PAID = "PAID"
    CANCELED = "CANCELED"
