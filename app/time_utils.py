from datetime import datetime, timezone


def utcnow() -> datetime:
    """Naive UTC timestamp.

    We deliberately strip the tzinfo so every datetime that touches the
    database is naive UTC. SQLite has no real timezone support, and mixing
    aware and naive datetimes in comparisons raises TypeError, so keeping a
    single convention avoids a whole class of subtle bugs.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)
