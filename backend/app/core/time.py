from datetime import UTC, datetime


def utc_now() -> datetime:
    """Return a naive UTC value for existing SQLAlchemy DateTime columns."""
    return datetime.now(UTC).replace(tzinfo=None)
