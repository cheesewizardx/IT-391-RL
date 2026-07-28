import requests
from bs4 import BeautifulSoup

import database as db
from services.ai_service import ai_service

HEADERS = {
    "User-Agent": "TinyLocalNewsApp/1.0"
}


def fetch_source(source):
    """
    Download and parse one RSS feed.
    Returns a list of article dictionaries.
    """

    response = requests.get(
        source["url"],
        headers=HEADERS,
        timeout=10
    )

    response.raise_for_status()

    soup = BeautifulSoup(response.text, "xml")

    articles = []

    for item in soup.find_all("item")[:20]:

        title = item.find("title")
        link = item.find("link")
        pub_date = item.find("pubDate")

        if not title or not link:
            continue

        articles.append({
            "source_id": source["id"],
            "title": title.get_text(strip=True),
            "link": link.get_text(strip=True),
            "published_at": (
                pub_date.get_text(strip=True)
                if pub_date else None
            )
        })

    return articles





def store_articles_for_source(source):

    articles = fetch_source(source)

    inserted = 0

    for article in articles:

        article_id = db.insert_article(
            article["source_id"],
            article["title"],
            article["link"],
            None,
            article["published_at"]
        )

        if not article_id:
            continue

        """        
        summary = ai_service.summarize_url(
            article["link"]
        )
        """
        summary = "Loading..."
        db.update_article_summary(
            article_id,
            summary
        )
        
        inserted += 1

    return inserted

def summarize_pending_articles():

    articles = db.get_articles_needing_summary()

    for article in articles:
        try:
            summary = ai_service.summarize_url(article["link"])

            db.update_article_summary(
                article["id"],
                summary
            )

        except Exception as e:
            print(f"Summary failed: {e}")