# services/article_service.py

import database as db
from services.rss_service import store_articles
from datetime import datetime, timedelta


def get_dashboard_articles(user_id=None, limit=20):
    """
    Returns articles formatted for the dashboard template.
    """

    articles = db.get_all_articles(limit=limit)

    # Check articles are in date
    if (is_article_outdated(articles[0][6])):
        db.remove_all_articles()
        refresh_articles()
        articles = db.get_all_articles(limit=limit)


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

def is_article_outdated(date: datetime) -> bool:
    """Checks if an article is outdated based on the time created, true if outdated, false if not"""

    # Get current time
    current_date = datetime.datetime.now()

    # Get differential
    diff = abs(date - current_date)

    return diff >= timedelta(hours=1)

