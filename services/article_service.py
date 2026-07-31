# services/article_service.py

import database as db
from services import article_filter_service
from services.rss_service import store_articles_for_source


def get_dashboard_articles(
    user_id=None,
    limit=20,
    *,
    time_range="all",
    selected_source_ids=None,
    keyword="",
    sort_order="default"
):
    """Returns articles formatted for the dashboard template."""

    if user_id:
        published_after = article_filter_service.get_time_cutoff(time_range)
        sort_direction = article_filter_service.get_sort_direction(sort_order)
        refresh_stale_user_sources(user_id)
        return db.get_articles_for_user(
            user_id,
            limit,
            published_after=published_after,
            selected_source_ids=selected_source_ids,
            keyword=keyword,
            sort_direction=sort_direction
        )

    return db.get_all_articles(limit=limit)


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
    #probably removable
    return store_articles_for_source()


def get_article(link):
    """
    Retrieve a single article by URL.
    """

    return db.get_article_by_link(link)

