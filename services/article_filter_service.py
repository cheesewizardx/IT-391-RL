"""Validation and conversion helpers for database-backed article filters."""

from datetime import datetime, timedelta, timezone


TIME_RANGES = {
    "48h": timedelta(hours=48),
    "7d": timedelta(days=7),
}
SUPPORTED_TIME_FILTERS = ("all", *TIME_RANGES.keys())
INVALID_TIME_FILTER_MESSAGE = "Invalid time filter. Use 'all', '48h', or '7d'."

SUPPORTED_SORT_ORDERS = ("default", "newest", "oldest")
INVALID_SORT_MESSAGE = "Invalid sort option. Use 'default', 'newest', or 'oldest'."

INVALID_SOURCE_MESSAGE = (
    "Invalid source filter. Use 'all' or dash-separated source IDs such as '1-2-7'."
)


def get_sort_direction(sort_order="default"):
    """Returns a safe SQL direction for a supported sort option."""
    if sort_order in ("default", "newest"):
        return "DESC"
    if sort_order == "oldest":
        return "ASC"

    raise ValueError(INVALID_SORT_MESSAGE)


def parse_source_ids(source_filter="all"):
    """Converts a dash-separated source filter into a unique ID list."""
    if source_filter is None:
        return None

    if not isinstance(source_filter, str):
        raise TypeError(INVALID_SOURCE_MESSAGE)

    source_filter = source_filter.strip()
    if not source_filter or source_filter.casefold() == "all":
        return None

    source_parts = source_filter.split("-")
    if any(not part.isdigit() or int(part) <= 0 for part in source_parts):
        raise ValueError(INVALID_SOURCE_MESSAGE)

    # dict preserves order while removing duplicate IDs.
    return list(dict.fromkeys(int(part) for part in source_parts))


def normalize_datetime(value):
    """Converts a database datetime or ISO date string to UTC."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    if not isinstance(value, datetime):
        return None

    # The application treats database dates without a timezone as UTC.
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def get_time_cutoff(time_range="all", now=None):
    """Returns the earliest publication date allowed by a time filter."""
    if time_range == "all":
        # None tells the database query not to add a date condition.
        return None

    if time_range not in TIME_RANGES:
        raise ValueError(INVALID_TIME_FILTER_MESSAGE)

    current_time = normalize_datetime(now) if now is not None else datetime.now(timezone.utc)
    if current_time is None:
        raise ValueError("The current time must be a valid datetime.")

    return current_time - TIME_RANGES[time_range]
