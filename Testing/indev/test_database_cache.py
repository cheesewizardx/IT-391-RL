from unittest.mock import MagicMock

import cache
import database


def setup_function():
    cache.clear()


def _mock_connection(rows):
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = rows
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
    return mock_conn


def test_get_all_sources_hits_db_once_across_two_calls(monkeypatch):
    rows = [(1, "Test Source", "http://example.com", "news", "desc")]
    mock_conn = _mock_connection(rows)
    create_connection_mock = MagicMock(return_value=mock_conn)
    monkeypatch.setattr(database, "create_connection", create_connection_mock)

    first = database.get_all_sources()
    second = database.get_all_sources()

    assert first == second
    assert create_connection_mock.call_count == 1


def test_get_all_articles_hits_db_once_across_two_calls(monkeypatch):
    rows = [(1, 1, "Title", "http://example.com/a", "summary", None, None, "Source")]
    mock_conn = _mock_connection(rows)
    create_connection_mock = MagicMock(return_value=mock_conn)
    monkeypatch.setattr(database, "create_connection", create_connection_mock)

    first = database.get_all_articles()
    second = database.get_all_articles()

    assert first == second
    assert create_connection_mock.call_count == 1


def test_get_sources_for_user_error_path_returns_none_and_is_not_cached(monkeypatch):
    create_connection_mock = MagicMock(return_value=None)
    monkeypatch.setattr(database, "create_connection", create_connection_mock)

    first = database.get_sources_for_user(1)
    second = database.get_sources_for_user(1)

    assert first is None
    assert second is None
    assert create_connection_mock.call_count == 2


def test_update_article_summary_clears_all_articles_cache_on_success(monkeypatch):
    mock_cursor = MagicMock()
    mock_cursor.rowcount = 1

    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value = mock_cursor

    monkeypatch.setattr(database, "create_connection", MagicMock(return_value=mock_conn))

    clear_all_mock = MagicMock()
    monkeypatch.setattr(database.get_all_articles, "clear_all", clear_all_mock)

    result = database.update_article_summary(1, "A real summary.")

    assert result is True
    clear_all_mock.assert_called_once_with()


def test_update_article_summary_does_not_clear_cache_when_no_row_updated(monkeypatch):
    mock_cursor = MagicMock()
    mock_cursor.rowcount = 0

    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value = mock_cursor

    monkeypatch.setattr(database, "create_connection", MagicMock(return_value=mock_conn))

    clear_all_mock = MagicMock()
    monkeypatch.setattr(database.get_all_articles, "clear_all", clear_all_mock)

    result = database.update_article_summary(999, "A real summary.")

    assert result is False
    clear_all_mock.assert_not_called()


def test_update_article_summary_still_succeeds_when_cache_clear_fails(monkeypatch):
    mock_cursor = MagicMock()
    mock_cursor.rowcount = 1

    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value = mock_cursor

    monkeypatch.setattr(database, "create_connection", MagicMock(return_value=mock_conn))

    clear_all_mock = MagicMock(
        side_effect=AttributeError("'function' object has no attribute 'clear_all'")
    )
    monkeypatch.setattr(database.get_all_articles, "clear_all", clear_all_mock)

    result = database.update_article_summary(1, "A real summary.")

    assert result is True
    clear_all_mock.assert_called_once_with()


def test_toggle_user_source_subscription_invalidates_sources_cache(monkeypatch):
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None  # not subscribed -> will subscribe

    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value = mock_cursor

    monkeypatch.setattr(database, "create_connection", MagicMock(return_value=mock_conn))

    invalidate_mock = MagicMock()
    monkeypatch.setattr(database.get_sources_for_user, "invalidate", invalidate_mock)

    result = database.toggle_user_source_subscription(user_id=1, source_id=2)

    assert result == {"success": True, "subscribed": True}
    invalidate_mock.assert_called_once_with(1)
