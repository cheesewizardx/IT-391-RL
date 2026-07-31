from unittest.mock import MagicMock

import services.rss_service as rss_service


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

ATOM_FEED_XML = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Example Feed</title>
  <entry>
    <title>Atom Article</title>
    <link href="https://example.com/atom" />
    <updated>2024-01-01T00:00:00Z</updated>
    <summary>Atom summary</summary>
  </entry>
</feed>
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


def test_fetch_source_handles_atom_feeds(monkeypatch):
    response = MagicMock(text=ATOM_FEED_XML)
    monkeypatch.setattr(rss_service.requests, "get", MagicMock(return_value=response))

    articles = rss_service.fetch_source({"id": 1, "url": "https://example.com/feed"})

    assert articles[0]["title"] == "Atom Article"
    assert articles[0]["link"] == "https://example.com/atom"
    assert articles[0]["description"] == "Atom summary"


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
