from unittest.mock import MagicMock

from services.ai_service import AIService


def _service_with_stub_summarize(monkeypatch):
    service = AIService()
    monkeypatch.setattr(service, "summarize", MagicMock(side_effect=lambda text: f"summary of: {text}"))
    return service


def test_summarize_url_uses_scraped_text_when_fetch_succeeds(monkeypatch):
    service = _service_with_stub_summarize(monkeypatch)
    monkeypatch.setattr(service, "get_article_text", MagicMock(return_value="real article text"))

    result = service.summarize_url("https://example.com/a1", fallback_text="rss description")

    assert result == "summary of: real article text"


def test_summarize_url_falls_back_to_description_when_fetch_fails(monkeypatch):
    service = _service_with_stub_summarize(monkeypatch)
    monkeypatch.setattr(service, "get_article_text", MagicMock(side_effect=Exception("404 Client Error: OK")))

    result = service.summarize_url("https://example.com/blocked", fallback_text="rss description")

    assert result == "summary of: rss description"


def test_summarize_url_reraises_when_fetch_fails_and_no_fallback(monkeypatch):
    service = _service_with_stub_summarize(monkeypatch)
    monkeypatch.setattr(service, "get_article_text", MagicMock(side_effect=Exception("404 Client Error: OK")))

    try:
        service.summarize_url("https://example.com/blocked")
        assert False, "expected an exception to propagate"
    except Exception as e:
        assert "404" in str(e)
