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

    for item in soup.find_all("item")[:5]:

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


def fetch_all_sources():

    sources = db.get_all_sources()

    all_articles = []

    for source in sources:

        try:
            all_articles.extend(fetch_source(source))
        except Exception as e:
            print(f"Failed to fetch {source['name']}: {e}")

    return all_articles


def store_articles():

    articles = fetch_all_sources()

    inserted = 0

    for article in articles:

        if db.get_article_by_link(article["link"]):
            continue

        summary = ai_service.summarize_url(article["link"])

        db.insert_article(
            article["source_id"],
            article["title"],
            article["link"],
            summary,
            article["published_at"]
        )

        inserted += 1

    return inserted