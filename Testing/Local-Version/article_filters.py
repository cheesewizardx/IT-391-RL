"""Helpers for normalizing and filtering news articles."""

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime


def parse_publication_date(item):
    """Parses an RSS publication date and normalizes it to UTC."""
    # RSS feeds usually store the date inside a <pubDate> tag.
    published_tag = item.find("pubDate")
    if published_tag is None:
        # Some feeds may not include a date, so let the caller handle it.
        return None

    try:
        # RSS dates look like: Tue, 28 Jul 2026 17:30:00 GMT
        published_at = parsedate_to_datetime(published_tag.get_text(strip=True))
        if published_at.tzinfo is None:
            # If the feed forgot the timezone, treat the date as UTC.
            published_at = published_at.replace(tzinfo=timezone.utc)

        # Keeping every date in UTC makes comparisons and sorting consistent.
        return published_at.astimezone(timezone.utc)
    except (TypeError, ValueError):
        # A bad date should not stop the rest of the feed from loading.
        return None


# Time filter names from the URL and the amount of time they represent.
# Example: /api/news?time=48h
TIME_RANGES = {
    "48h": timedelta(hours=48),
    "7d": timedelta(days=7),
}
SUPPORTED_TIME_FILTERS = ("all", *TIME_RANGES.keys())
INVALID_TIME_FILTER_MESSAGE = "Invalid time filter. Use 'all', '48h', or '7d'."

# Sorting is separate from filtering: it changes order, not which articles appear.
SUPPORTED_SORT_ORDERS = ("default", "newest", "oldest")
INVALID_SORT_MESSAGE = "Invalid sort option. Use 'default', 'newest', or 'oldest'."


def normalize_datetime(value):
    """Converts a datetime or ISO date string to a UTC datetime."""
    # API article dates are stored as ISO strings, but tests may pass datetimes.
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    if not isinstance(value, datetime):
        return None

    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def filter_by_time(articles, time_range="all", now=None):
    """Returns articles published within the selected time range."""
    if time_range == "all":
        # Return a new list without removing any articles.
        return list(articles)

    #  Stop unsupported URL values before trying to calculate a cutoff.
    if time_range not in TIME_RANGES:
        raise ValueError(INVALID_TIME_FILTER_MESSAGE)

    current_time = normalize_datetime(now) if now is not None else datetime.now(timezone.utc)
    if current_time is None:
        raise ValueError("The current time must be a valid datetime.")

    # Articles at the exact cutoff are included.
    cutoff = current_time - TIME_RANGES[time_range]
    filtered_articles = []

    for article in articles:
        published_at = normalize_datetime(article.get("published_at"))

        # Undated articles cannot be confirmed as recent, so limited ranges skip them.
        if published_at is not None and published_at >= cutoff:
            filtered_articles.append(article)

    return filtered_articles


def sort_by_newest(articles):
    """Returns articles ordered from newest to oldest, with undated articles last."""
    # Give missing/bad dates the oldest possible value so they appear last.
    oldest_date = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(
        articles,
        key=lambda article: normalize_datetime(article.get("published_at")) or oldest_date,
        reverse=True
    )


def sort_by_oldest(articles):
    """Returns articles ordered from oldest to newest, with undated articles last."""
    # Give missing/bad dates the newest possible value so they appear last.
    newest_date = datetime.max.replace(tzinfo=timezone.utc)
    return sorted(
        articles,
        key=lambda article: normalize_datetime(article.get("published_at")) or newest_date
    )


def filter_by_keyword(articles, keyword):
    """Returns articles whose title or summary contains the keyword."""
    if not isinstance(keyword, str) or not keyword.strip():
        # An empty search should behave like no keyword filter was selected.
        return list(articles)

    # casefold lets searches like "JAPAN" match titles containing "Japan".
    normalized_keyword = keyword.strip().casefold()
    filtered_articles = []

    for article in articles:
        # Missing titles or summaries become empty strings instead of causing errors.
        title = str(article.get("title") or "").casefold()
        summary = str(article.get("summary") or "").casefold()

        # Keep the article if the search text appears in either field.
        if normalized_keyword in title or normalized_keyword in summary:
            filtered_articles.append(article)

    return filtered_articles


def filter_by_source(articles, source):
    """Returns articles that exactly match the selected source name."""
    if not isinstance(source, str) or not source.strip() or source.strip().casefold() == "all":
        # Empty or "all" means the user does not want to limit the source.
        return list(articles)

    # Normalize both values so source=bbc still matches an article marked BBC.
    normalized_source = source.strip().casefold()
    filtered_articles = []

    for article in articles:
        article_source = str(article.get("source") or "").strip().casefold()

        # Use an exact match so short text does not accidentally match another source.
        if article_source == normalized_source:
            filtered_articles.append(article)

    return filtered_articles
