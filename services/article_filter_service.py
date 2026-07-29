"""Filtering and sorting helpers for cached news articles."""

from datetime import datetime, timedelta, timezone


# Time filter names used by the API and the amount of time they represent.
TIME_RANGES = {
    "48h": timedelta(hours=48),
    "7d": timedelta(days=7),
}
SUPPORTED_TIME_FILTERS = ("all", *TIME_RANGES.keys())
INVALID_TIME_FILTER_MESSAGE = "Invalid time filter. Use 'all', '48h', or '7d'."

# Sorting changes article order without removing any results.
SUPPORTED_SORT_ORDERS = ("default", "newest", "oldest")
INVALID_SORT_MESSAGE = "Invalid sort option. Use 'default', 'newest', or 'oldest'."

# WIP: the caching/AI pipeline will eventually save one of these labels per article.
SUPPORTED_IMPACT_FILTERS = ("all", "good", "bad", "neutral", "unknown")
INVALID_IMPACT_MESSAGE = (
    "Invalid impact filter. Use 'all', 'good', 'bad', 'neutral', or 'unknown'."
)


def normalize_datetime(value):
    """Converts a database datetime or ISO date string to UTC."""
    # PostgreSQL normally returns a datetime, while API data may use an ISO string.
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


def filter_by_time(articles, time_range="all", now=None):
    """Returns cached articles published within the selected time range."""
    if time_range == "all":
        return list(articles)

    if time_range not in TIME_RANGES:
        raise ValueError(INVALID_TIME_FILTER_MESSAGE)

    # A supplied current time keeps automated tests predictable.
    current_time = normalize_datetime(now) if now is not None else datetime.now(timezone.utc)
    if current_time is None:
        raise ValueError("The current time must be a valid datetime.")

    cutoff = current_time - TIME_RANGES[time_range]
    filtered_articles = []

    for article in articles:
        published_at = normalize_datetime(article.get("published_at"))

        # Undated articles cannot be confirmed as recent, so limited ranges skip them.
        if published_at is not None and published_at >= cutoff:
            filtered_articles.append(article)

    return filtered_articles


def sort_by_newest(articles):
    """Returns articles from newest to oldest, with undated articles last."""
    oldest_date = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(
        articles,
        key=lambda article: normalize_datetime(article.get("published_at")) or oldest_date,
        reverse=True
    )


def sort_by_oldest(articles):
    """Returns articles from oldest to newest, with undated articles last."""
    newest_date = datetime.max.replace(tzinfo=timezone.utc)
    return sorted(
        articles,
        key=lambda article: normalize_datetime(article.get("published_at")) or newest_date
    )


def sort_articles(articles, sort_order="default"):
    """Applies one of the supported article sort orders."""
    if sort_order == "default":
        return list(articles)
    if sort_order == "newest":
        return sort_by_newest(articles)
    if sort_order == "oldest":
        return sort_by_oldest(articles)

    raise ValueError(INVALID_SORT_MESSAGE)


def filter_by_keyword(articles, keyword):
    """Returns articles whose title or summary contains the keyword."""
    if not isinstance(keyword, str) or not keyword.strip():
        # An empty search means no keyword filter was selected.
        return list(articles)

    # casefold allows searches to match regardless of capitalization.
    normalized_keyword = keyword.strip().casefold()
    filtered_articles = []

    for article in articles:
        # Cached articles may not have a summary yet, so missing values become empty text.
        title = str(article.get("title") or "").casefold()
        summary = str(article.get("summary") or "").casefold()

        if normalized_keyword in title or normalized_keyword in summary:
            filtered_articles.append(article)

    return filtered_articles


def filter_by_source(articles, source_name):
    """Returns cached articles that match the selected source name."""
    if (
        not isinstance(source_name, str)
        or not source_name.strip()
        or source_name.strip().casefold() == "all"
    ):
        # Empty or "all" means the user wants articles from every source.
        return list(articles)

    normalized_source = source_name.strip().casefold()
    filtered_articles = []

    for article in articles:
        # Main database queries use source_name; source supports older/test data.
        article_source = article.get("source_name") or article.get("source") or ""
        article_source = str(article_source).strip().casefold()

        # Exact matching prevents a short name from partially matching another source.
        if article_source == normalized_source:
            filtered_articles.append(article)

    return filtered_articles


def filter_by_impact(articles, impact="all"):
    """Returns cached articles that match the selected impact label."""
    if not isinstance(impact, str) or not impact.strip():
        return list(articles)

    normalized_impact = impact.strip().casefold()
    if normalized_impact not in SUPPORTED_IMPACT_FILTERS:
        raise ValueError(INVALID_IMPACT_MESSAGE)

    if normalized_impact == "all":
        return list(articles)

    filtered_articles = []
    for article in articles:
        # Until classification is connected, missing labels count as unknown.
        article_impact = str(article.get("impact") or "unknown").strip().casefold()
        if article_impact == normalized_impact:
            filtered_articles.append(article)

    return filtered_articles


def apply_article_filters(
    articles,
    time_range="all",
    source_name="all",
    keyword="",
    impact="all",
    sort_order="default",
    now=None
):
    """Applies all supported filters and sorting to cached articles."""
    # Remove nonmatching articles first, then sort the smaller final result.
    filtered_articles = filter_by_time(articles, time_range, now)
    filtered_articles = filter_by_source(filtered_articles, source_name)
    filtered_articles = filter_by_impact(filtered_articles, impact)
    filtered_articles = filter_by_keyword(filtered_articles, keyword)

    return sort_articles(filtered_articles, sort_order)
