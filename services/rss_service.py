import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests
from bs4 import BeautifulSoup

import database as db
from services.ai_service import ai_service, SummarizationError

# Summaries are I/O bound (article fetch + Gemini call), so a small thread
# pool speeds a batch up roughly by this factor. Kept modest to stay under
# Gemini free-tier rate limits and the gunicorn thread count.
MAX_SUMMARY_WORKERS = 4

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def parse_published(raw):
    """Parse an RSS (RFC 822) or Atom (ISO 8601) date string.

    Returns a naive UTC datetime, or None if the string is missing or
    unparseable. Parsing here instead of passing the raw string to Postgres
    means one bad date can't fail the whole article INSERT.
    """
    if not raw:
        return None

    parsed = None

    try:
        parsed = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None

    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)

    return parsed


def _item_link(item):
    """Extract the article URL from an RSS <link> or Atom <link href=...>."""
    link = item.find("link")

    if not link:
        return None

    # RSS puts the URL in the tag text; Atom uses an href attribute.
    return link.get_text(strip=True) or link.get("href")


def fetch_source(source):
    """
    Download and parse one RSS or Atom feed.
    Returns a list of article dictionaries.
    """

    response = requests.get(
        source["url"],
        headers=HEADERS,
        timeout=10
    )

    response.raise_for_status()

    soup = BeautifulSoup(response.text, "xml")

    # Bot walls (e.g. AWS WAF) can return 2xx with an HTML challenge page,
    # which would otherwise silently parse to zero articles. Raising makes
    # the refresh loop log it as a failure instead of hiding it.
    if soup.find("channel") is None and soup.find("feed") is None:
        raise ValueError(
            f"Response is not an RSS/Atom feed "
            f"(content-type: {response.headers.get('Content-Type')})"
        )

    # RSS feeds use <item>, Atom feeds (e.g. The Verge) use <entry>.
    items = soup.find_all("item")[:20] or soup.find_all("entry")[:20]

    articles = []

    for item in items:

        title = item.find("title")
        link = _item_link(item)
        # pubDate is RSS 2.0; published/updated are Atom; date is RSS 1.0 dc:date.
        pub_date = (
            item.find("pubDate")
            or item.find("published")
            or item.find("updated")
            or item.find("date")
        )
        # description is RSS; summary/content are Atom.
        description = item.find("description") or item.find("summary") or item.find("content")

        if not title or not link:
            continue

        articles.append({
            "source_id": source["id"],
            "title": title.get_text(strip=True),
            "link": link,
            "published_at": parse_published(
                pub_date.get_text(strip=True) if pub_date else None
            ),
            "description": (
                description.get_text(strip=True)
                if description else None
            )
        })

    return articles





def store_articles_for_source(source):

    articles = fetch_source(source)

    inserted = 0

    for article in articles:

        # "Loading..." is under the 12-char threshold in
        # get_articles_needing_summary, so new articles are picked up by the
        # summarization routine. Inserted directly instead of a separate
        # update_article_summary call, which cost an extra query plus a
        # dashboard-cache clear per article.
        article_id = db.insert_article(
            article["source_id"],
            article["title"],
            article["link"],
            "Loading...",
            article["published_at"],
            article["description"]
        )

        if not article_id:
            continue

        inserted += 1

    return inserted

# Stops the background routine and a /tasks/summarize POST (or two overlapping
# POSTs) from grabbing the same pending batch and paying Gemini twice for it.
_summarize_run_lock = threading.Lock()


def summarize_pending_articles(limit=10):

    if not _summarize_run_lock.acquire(blocking=False):
        print("Summarization run already in progress, skipping overlapping run")
        return 0

    try:
        return _summarize_pending_articles(limit)
    finally:
        _summarize_run_lock.release()


def _summarize_pending_articles(limit):

    if not ai_service.available():
        # Don't touch the queue at all - summarize() would otherwise return
        # a canned "no API key configured" string as a normal (non-error)
        # result, which gets written and permanently excluded from retry
        #  Skipping means once the key is fixed, these articles get a real attempt instead of having
        # already been burned.
        print("AI service unavailable (no Gemini API key), skipping summarization run")
        return 0

    articles = db.get_articles_needing_summary(limit)

    if not articles:
        return 0

    def summarize_one(article):
        try:
            summary = ai_service.summarize_url(
                article["link"],
                fallback_text=article.get("description")
            )

            db.update_article_summary(
                article["id"],
                summary
            )

            return True

        except SummarizationError as e:
            # Gemini-side failure (rate limit, outage) - transient, so leave
            # the article pending and let a later run retry it instead of
            # permanently burning it with "Summary Unavailable".
            print(f"Summary deferred (transient AI error): {e}")
            return False

        except Exception as e:
            print(f"Summary failed: {e}")
            # Article-side failure (dead link, paywall, no text). Mark it
            # done (non-retryable) so this article stops being reselected by
            # get_articles_needing_summary's char_length < 12 filter every
            # run, starving everything behind it in the queue.
            db.update_article_summary(article["id"], "Summary Unavailable")
            return False

    # Each worker gets its own DB connection via the db helpers, and the
    # ttl_cache invalidation behind update_article_summary is lock-protected,
    # so running the batch concurrently is safe.
    workers = min(MAX_SUMMARY_WORKERS, len(articles))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(summarize_one, articles))

    return sum(results)