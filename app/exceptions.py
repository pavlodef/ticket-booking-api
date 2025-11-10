class DomainError(Exception):
    """Base class for expected, business-level failures.

    Each subclass carries the HTTP status it maps to. The router layer stays
    free of HTTP-vs-domain translation logic; a single handler does it.
    """

    status_code = 400
    detail = "Request could not be processed"

    def __init__(self, detail: str | None = None) -> None:
        if detail is not None:
            self.detail = detail
        super().__init__(self.detail)


class NotFoundError(DomainError):
    status_code = 404
    detail = "Resource not found"


class SoldOutError(DomainError):
    status_code = 409
    detail = "No tickets available for this event"


class HoldExpiredError(DomainError):
    status_code = 409
    detail = "Booking hold has expired"


class AlreadyPaidError(DomainError):
    status_code = 409
    detail = "Booking has already been paid"


class IdempotencyConflictError(DomainError):
    status_code = 409
    detail = "Idempotency-Key was already used for a different request"
