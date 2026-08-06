from datetime import datetime
from unittest.mock import MagicMock

import services.rss_service as rss_service
from services.ai_service import SummarizationError


ATOM_FEED_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Atom Test Feed</title>
  <entry>
    <title>Atom Article</title>
    <link rel="alternate" type="text/html" href="https://example.com/atom-1"/>
    <published>2024-01-01T12:00:00-05:00</published>
    <summary>An Atom summary.</summary>
  </entry>
</feed>
"""

NOT_A_FEED_HTML = """<!DOCTYPE html>
<html><head><title>Checking your browser</title></head>
<body>bot challenge page</body></html>
"""

FEED_XML_WITH_DESCRIPTION = """<?xml version="1.0"?>
<rss version="2.0">
  <channel>
    <item>
      <title>Test Article</title>
      <link>https://example.com/a1</link>
      <pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate>
      <description>A short RSS summary of the article.</description>
    </item>
  </channel>
</rss>
"""

FEED_XML_WITHOUT_DESCRIPTION = """<?xml version="1.0"?>
<rss version="2.0">
  <channel>
    <item>
      <title>Test Article</title>
      <link>https://example.com/a1</link>
      <pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


def test_fetch_source_captures_description_when_present(monkeypatch):
    response = MagicMock(text=FEED_XML_WITH_DESCRIPTION)
    monkeypatch.setattr(rss_service.requests, "get", MagicMock(return_value=response))

    articles = rss_service.fetch_source({"id": 1, "url": "https://example.com/feed"})

    assert articles[0]["description"] == "A short RSS summary of the article."


def test_fetch_source_description_is_none_when_absent(monkeypatch):
    response = MagicMock(text=FEED_XML_WITHOUT_DESCRIPTION)
    monkeypatch.setattr(rss_service.requests, "get", MagicMock(return_value=response))

    articles = rss_service.fetch_source({"id": 1, "url": "https://example.com/feed"})

    assert articles[0]["description"] is None


def test_fetch_source_parses_atom_feeds(monkeypatch):
    response = MagicMock(text=ATOM_FEED_XML)
    monkeypatch.setattr(rss_service.requests, "get", MagicMock(return_value=response))

    articles = rss_service.fetch_source({"id": 1, "url": "https://example.com/feed"})

    assert len(articles) == 1
    assert articles[0]["title"] == "Atom Article"
    assert articles[0]["link"] == "https://example.com/atom-1"
    assert articles[0]["published_at"] == datetime(2024, 1, 1, 17, 0, 0)
    assert articles[0]["description"] == "An Atom summary."


def test_fetch_source_raises_when_response_is_not_a_feed(monkeypatch):
    response = MagicMock(text=NOT_A_FEED_HTML)
    monkeypatch.setattr(rss_service.requests, "get", MagicMock(return_value=response))

    try:
        rss_service.fetch_source({"id": 1, "url": "https://example.com/feed"})
        assert False, "expected ValueError for non-feed response"
    except ValueError as e:
        assert "not an RSS/Atom feed" in str(e)


def test_fetch_source_parses_rss_pub_date_to_datetime(monkeypatch):
    response = MagicMock(text=FEED_XML_WITH_DESCRIPTION)
    monkeypatch.setattr(rss_service.requests, "get", MagicMock(return_value=response))

    articles = rss_service.fetch_source({"id": 1, "url": "https://example.com/feed"})

    assert articles[0]["published_at"] == datetime(2024, 1, 1, 0, 0, 0)


def test_parse_published_returns_none_for_garbage_and_missing():
    assert rss_service.parse_published(None) is None
    assert rss_service.parse_published("") is None
    assert rss_service.parse_published("not a date") is None


def test_store_articles_inserts_loading_placeholder_directly(monkeypatch):
    response = MagicMock(text=FEED_XML_WITH_DESCRIPTION)
    monkeypatch.setattr(rss_service.requests, "get", MagicMock(return_value=response))
    insert_mock = MagicMock(return_value=42)
    monkeypatch.setattr(rss_service.db, "insert_article", insert_mock)
    update_mock = MagicMock()
    monkeypatch.setattr(rss_service.db, "update_article_summary", update_mock)

    inserted = rss_service.store_articles_for_source({"id": 1, "url": "https://example.com/feed"})

    assert inserted == 1
    assert insert_mock.call_args[0][3] == "Loading..."
    update_mock.assert_not_called()


def test_summarize_pending_articles_returns_count_of_successes(monkeypatch):
    articles = [
        {"id": 1, "link": "https://example.com/a1"},
        {"id": 2, "link": "https://example.com/a2"},
    ]
    monkeypatch.setattr(rss_service.ai_service, "available", MagicMock(return_value=True))
    monkeypatch.setattr(rss_service.db, "get_articles_needing_summary", MagicMock(return_value=articles))
    monkeypatch.setattr(rss_service.ai_service, "summarize_url", MagicMock(return_value="A summary."))
    update_mock = MagicMock()
    monkeypatch.setattr(rss_service.db, "update_article_summary", update_mock)

    result = rss_service.summarize_pending_articles()

    assert result == 2
    assert update_mock.call_count == 2


def test_summarize_pending_articles_skips_failures_but_counts_successes(monkeypatch):
    articles = [
        {"id": 1, "link": "https://example.com/a1"},
        {"id": 2, "link": "https://example.com/a2"},
    ]
    monkeypatch.setattr(rss_service.ai_service, "available", MagicMock(return_value=True))
    monkeypatch.setattr(rss_service.db, "get_articles_needing_summary", MagicMock(return_value=articles))

    def fake_summarize_url(link, fallback_text=None):
        if link.endswith("a1"):
            raise Exception("fetch failed")
        return "A summary."

    monkeypatch.setattr(rss_service.ai_service, "summarize_url", MagicMock(side_effect=fake_summarize_url))
    update_mock = MagicMock()
    monkeypatch.setattr(rss_service.db, "update_article_summary", update_mock)

    result = rss_service.summarize_pending_articles()

    assert result == 1
    assert update_mock.call_count == 2


def test_summarize_pending_articles_marks_permanent_failures_as_unavailable(monkeypatch):
    articles = [
        {"id": 1, "link": "https://example.com/blocked", "description": None},
    ]
    monkeypatch.setattr(rss_service.ai_service, "available", MagicMock(return_value=True))
    monkeypatch.setattr(rss_service.db, "get_articles_needing_summary", MagicMock(return_value=articles))
    monkeypatch.setattr(
        rss_service.ai_service, "summarize_url", MagicMock(side_effect=Exception("404 Client Error"))
    )
    update_mock = MagicMock()
    monkeypatch.setattr(rss_service.db, "update_article_summary", update_mock)

    result = rss_service.summarize_pending_articles()

    assert result == 0
    update_mock.assert_called_once_with(1, "Summary Unavailable")


def test_summarize_pending_articles_passes_description_as_fallback(monkeypatch):
    articles = [
        {"id": 1, "link": "https://example.com/a1", "description": "RSS snippet text"},
    ]
    monkeypatch.setattr(rss_service.ai_service, "available", MagicMock(return_value=True))
    monkeypatch.setattr(rss_service.db, "get_articles_needing_summary", MagicMock(return_value=articles))
    summarize_url_mock = MagicMock(return_value="A summary.")
    monkeypatch.setattr(rss_service.ai_service, "summarize_url", summarize_url_mock)
    monkeypatch.setattr(rss_service.db, "update_article_summary", MagicMock())

    rss_service.summarize_pending_articles()

    summarize_url_mock.assert_called_once_with(
        "https://example.com/a1", fallback_text="RSS snippet text"
    )


def test_summarize_pending_articles_leaves_article_pending_on_transient_ai_error(monkeypatch):
    articles = [
        {"id": 1, "link": "https://example.com/a1", "description": "text"},
    ]
    monkeypatch.setattr(rss_service.ai_service, "available", MagicMock(return_value=True))
    monkeypatch.setattr(rss_service.db, "get_articles_needing_summary", MagicMock(return_value=articles))
    monkeypatch.setattr(
        rss_service.ai_service, "summarize_url",
        MagicMock(side_effect=SummarizationError("429 rate limited"))
    )
    update_mock = MagicMock()
    monkeypatch.setattr(rss_service.db, "update_article_summary", update_mock)

    result = rss_service.summarize_pending_articles()

    assert result == 0
    # No write at all: the article stays pending for the next run instead of
    # being permanently marked "Summary Unavailable".
    update_mock.assert_not_called()


def test_summarize_pending_articles_skips_run_when_already_running(monkeypatch):
    monkeypatch.setattr(rss_service.ai_service, "available", MagicMock(return_value=True))
    get_articles_mock = MagicMock(return_value=[])
    monkeypatch.setattr(rss_service.db, "get_articles_needing_summary", get_articles_mock)

    rss_service._summarize_run_lock.acquire()
    try:
        result = rss_service.summarize_pending_articles()
    finally:
        rss_service._summarize_run_lock.release()

    assert result == 0
    get_articles_mock.assert_not_called()


def test_summarize_pending_articles_forwards_limit_to_db(monkeypatch):
    monkeypatch.setattr(rss_service.ai_service, "available", MagicMock(return_value=True))
    get_articles_mock = MagicMock(return_value=[])
    monkeypatch.setattr(rss_service.db, "get_articles_needing_summary", get_articles_mock)

    rss_service.summarize_pending_articles(limit=25)

    get_articles_mock.assert_called_once_with(25)


def test_summarize_pending_articles_returns_zero_when_nothing_pending(monkeypatch):
    monkeypatch.setattr(rss_service.ai_service, "available", MagicMock(return_value=True))
    monkeypatch.setattr(rss_service.db, "get_articles_needing_summary", MagicMock(return_value=[]))

    result = rss_service.summarize_pending_articles()

    assert result == 0


def test_summarize_pending_articles_skips_entirely_when_ai_service_unavailable(monkeypatch):
    monkeypatch.setattr(rss_service.ai_service, "available", MagicMock(return_value=False))
    get_articles_mock = MagicMock()
    monkeypatch.setattr(rss_service.db, "get_articles_needing_summary", get_articles_mock)
    update_mock = MagicMock()
    monkeypatch.setattr(rss_service.db, "update_article_summary", update_mock)

    result = rss_service.summarize_pending_articles()

    assert result == 0
    get_articles_mock.assert_not_called()
    update_mock.assert_not_called()
