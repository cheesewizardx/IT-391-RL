import requests
from bs4 import BeautifulSoup

import database as db
from services.ai_service import ai_service

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def fetch_source(source):
    """
    Download and parse one RSS/Atom feed.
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
    entries = soup.find_all(["item", "entry"])

    for item in entries[:20]:
        title = item.find(["title", "id"])
        link = item.find("link")
        pub_date = item.find(["pubDate", "updated", "published"])
        description = item.find(["description", "summary"])

        if not title or not link:
            continue

        link_text = link.get("href") or link.get_text(strip=True)

        articles.append({
            "source_id": source["id"],
            "title": title.get_text(strip=True),
            "link": link_text,
            "published_at": (
                pub_date.get_text(strip=True)
                if pub_date else None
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

        article_id = db.insert_article(
            article["source_id"],
            article["title"],
            article["link"],
            None,
            article["published_at"],
            article["description"]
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

    if not ai_service.available():
        # Don't touch the queue at all - summarize() would otherwise return
        # a canned "no API key configured" string as a normal (non-error)
        # result, which gets written and permanently excluded from retry
        #  Skipping means once the key is fixed, these articles get a real attempt instead of having
        # already been burned.
        print("AI service unavailable (no Gemini API key), skipping summarization run")
        return 0

    articles = db.get_articles_needing_summary()

    summarized = 0

    for article in articles:
        try:
            summary = ai_service.summarize_url(
                article["link"],
                fallback_text=article.get("description")
            )

            db.update_article_summary(
                article["id"],
                summary
            )

            summarized += 1

        except Exception as e:
            print(f"Summary failed: {e}")
            # Mark it done (non-retryable) so this article stops being
            # reselected by get_articles_needing_summary's char_length < 12
            # filter every run, starving everything behind it in the queue.
            db.update_article_summary(article["id"], "Summary Unavailable")

    return summarized