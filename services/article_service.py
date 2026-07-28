# services/article_service.py

import database as db
from services.rss_service import store_articles


def get_dashboard_articles(user_id=None, limit=20):
    """
    Returns articles formatted for the dashboard template.
    """
    if user_id:
        refresh_stale_user_sources(user_id)

    articles = db.get_articles_for_user(user_id, limit=limit)

    formatted = []

    for article in articles:
        formatted.append({
            "id": article[0],
            "source_id": article[1],
            "title": article[2],
            "link": article[3],
            "summary": article[4],
            "published_at": article[5],
            "created_at": article[6],
            "source": article[7]
        })

    return formatted


def refresh_stale_user_sources(user_id):
    """
    Refresh RSS sources for a specific user if they are stale.
    """

    stale_sources = db.get_stale_sources_for_user(user_id)

    for source in stale_sources:

        try:
            print(f"Refreshing {source['name']}")

            store_articles_for_source(source)

            db.update_source_last_scraped(
                source["id"]
            )

        except Exception as e:
            print(
                f"Failed refreshing {source['name']}: {e}"
            )


def refresh_articles():
    """
    Fetch new RSS articles and store them.
    Returns the number of new articles inserted.
    """

    return store_articles()


def get_article(link):
    """
    Retrieve a single article by URL.
    """

    return db.get_article_by_link(link)