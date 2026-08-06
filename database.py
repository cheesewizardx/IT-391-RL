# database.py - Simple database implementation for user management
from datetime import timezone
import os

import psycopg
from cache import ttl_cache

def create_connection():
    """Create a database connection"""
    try:
        db_name = os.environ.get('DB_NAME', 'Website_Testing')
        db_user = os.environ.get('DB_USER', 'postgres')
        db_password = os.environ.get('DB_PASSWORD', '')  # Use environment variable in production
        instance_connection_name = os.environ.get('INSTANCE_CONNECTION_NAME')

        if instance_connection_name:
            db_host = f"/cloudsql/{instance_connection_name}"
        else:
            db_host = os.environ.get('DB_HOST', 'localhost')

        db_port = os.environ.get('DB_PORT', '5432')

        conn = psycopg.connect(
            dbname=db_name,
            user=db_user,
            password=db_password,
            host=db_host,
            port=db_port
        )
        return conn

    except Exception as e:
        print(f"Database connection error: {e}")
        return None


def ensure_users_table(cursor):
    """Ensure the users table and required account columns exist."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username VARCHAR(50) UNIQUE NOT NULL,
            hashed_password TEXT NOT NULL,
            email TEXT,
            first_name TEXT,
            last_name TEXT,
            theme TEXT DEFAULT 'light',
            digest_hours INTEGER DEFAULT 48,
            notifications_enabled BOOLEAN DEFAULT TRUE
        )
    """)



# (old_url, new_name, new_url, new_description); None description = keep.
# All verified working through rss_service.fetch_source on 2026-08-06.
_SOURCE_FEED_FIXES = [
    ("https://www.ft.com/home/rss",
     "Financial Times", "https://www.ft.com/rss/home", None),
    ("https://www.wsj.com/xml/rss/2.0/home_page.xml",
     "The Wall Street Journal", "https://feeds.a.dj.com/rss/RSSWorldNews.xml", None),
    ("https://www.washingtonpost.com/wp-feeds/national/index.xml",
     "The Washington Post", "https://feeds.washingtonpost.com/rss/national", None),
    ("https://www.reuters.com/arc/outbound-rss?service=latest",
     "Sky News", "https://feeds.skynews.com/feeds/rss/world.xml",
     "British international news network"),
    ("https://apnews.com/apf-top-news.rss",
     "Politico", "https://rss.politico.com/politics-news.xml",
     "American political journalism"),
    ("http://espn.go.com/espn/rss/news",
     "CBS Sports", "https://www.cbssports.com/rss/headlines/",
     "Sports news coverage"),
    ("https://www.nationalgeographic.com/news/feed/",
     "ScienceDaily", "https://www.sciencedaily.com/rss/all.xml",
     "Science research news"),
]


def ensure_sources_table(cursor):
    """Ensure the sources table exists with all required columns."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sources (
            id SERIAL PRIMARY KEY,
            name VARCHAR(100) UNIQUE NOT NULL,
            url TEXT,
            category VARCHAR(50),
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # ADD COLUMN IF NOT EXISTS so this also patches an already-deployed table
    # that predates the last_scraped column.
    cursor.execute("""
        ALTER TABLE sources ADD COLUMN IF NOT EXISTS last_scraped TIMESTAMP
    """)
    # Feeds that died upstream: moved (FT, WSJ, WaPo) or killed/bot-walled
    # entirely (Reuters, AP, ESPN, NatGeo - replaced with comparable working
    # sources in the same category). Keyed by the old URL so an
    # already-seeded database gets patched in place, keeping subscriptions
    # attached via the unchanged source id. Idempotent: once rewritten, the
    # WHERE clause no longer matches anything.
    for old_url, new_name, new_url, new_description in _SOURCE_FEED_FIXES:
        cursor.execute("""
            UPDATE sources
            SET name = %s,
                url = %s,
                description = COALESCE(%s, description)
            WHERE url = %s
              AND NOT EXISTS (
                  SELECT 1 FROM sources other
                  WHERE other.name = %s AND other.url <> %s
              )
        """, (new_name, new_url, new_description, old_url, new_name, old_url))


def ensure_user_sources_table(cursor):
    """Ensure the user-sources association table exists."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_sources (
            user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            source_id INTEGER REFERENCES sources(id) ON DELETE CASCADE,
            subscribed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, source_id)
        )
    """)


def ensure_articles_table(cursor):
    """Ensure the articles table exists with all required columns."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS articles (
            id SERIAL PRIMARY KEY,
            source_id INTEGER REFERENCES sources(id) ON DELETE CASCADE,
            title TEXT,
            link TEXT UNIQUE,
            summary TEXT,
            published_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # ADD COLUMN IF NOT EXISTS so this also patches an already-deployed table
    # that predates the description column.
    cursor.execute("""
        ALTER TABLE articles ADD COLUMN IF NOT EXISTS description TEXT
    """)

def ensure_article_feedback_table(cursor):
    """Ensure the article feedback table exists."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS article_feedback (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,

            reaction VARCHAR(10),
            quality VARCHAR(10),

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            UNIQUE(user_id, article_id),

            CHECK (
                reaction IS NULL
                OR reaction IN ('like', 'dislike')
            ),

            CHECK (
                quality IS NULL
                OR quality IN ('good', 'poor')
            )
        )
    """)




def insert_user(username: str, hashed_password: bytes, email: str = None, first_name: str = None, last_name: str = None) -> int:
    """Inserts a new user into the database"""
    db = create_connection()

    if not db:
        return 0

    try:
        with db.cursor() as cursor:
            ensure_users_table(cursor)
            cursor.execute(
                "INSERT INTO users (username, hashed_password, email, first_name, last_name) VALUES (%s, %s, %s, %s, %s)",
                [username, hashed_password.decode('utf-8'), email, first_name, last_name]
            )
            db.commit()
            print("User inserted successfully")
            return 1
    except psycopg.IntegrityError:
        db.rollback()
        print("Username already exists")
        return 0
    except Exception as e:
        print(f"The error '{e}' occurred")
        if db:
            db.rollback()
        return 0
    finally:
        if db:
            db.close()


def retrieve_user_password(username: str) -> bytes:
    """Retrieves the hashed password for a given username from the database"""
    db = create_connection()

    if not db:
        return None

    try:
        with db.cursor() as cursor:
            cursor.execute("SELECT hashed_password FROM users WHERE username = %s", [username])
            result = cursor.fetchone()
            if result:
                return result[0].encode('utf-8')
            return None
    except Exception as e:
        print(f"The error '{e}' occurred")
        return None
    finally:
        if db:
            db.close()


def retrieve_user_profile(username: str) -> dict:
    """Retrieves the user profile and settings from the database"""
    db = create_connection()

    if not db:
        return None

    try:
        with db.cursor() as cursor:
            ensure_users_table(cursor)
            cursor.execute(
                "SELECT username, email, first_name, last_name, theme, digest_hours, notifications_enabled FROM users WHERE username = %s",
                [username]
            )
            row = cursor.fetchone()
            if row:
                return {
                    'username': row[0],
                    'email': row[1],
                    'first_name': row[2],
                    'last_name': row[3],
                    'theme': row[4] or 'light',
                    'digest_hours': row[5] or 48,
                    'notifications_enabled': row[6] if row[6] is not None else True
                }
            return None
    except Exception as e:
        print(f"The error '{e}' occurred")
        return None
    finally:
        if db:
            db.close()


def update_user_settings(username: str, email: str, first_name: str, last_name: str, theme: str, digest_hours: int, notifications_enabled: bool) -> int:
    """Updates settings for an existing user"""
    db = create_connection()

    if not db:
        return 0

    try:
        with db.cursor() as cursor:
            ensure_users_table(cursor)
            cursor.execute(
                """
                UPDATE users
                SET email = %s,
                    first_name = %s,
                    last_name = %s,
                    theme = %s,
                    digest_hours = %s,
                    notifications_enabled = %s
                WHERE username = %s
                """,
                [email, first_name, last_name, theme, digest_hours, notifications_enabled, username]
            )
            if cursor.rowcount == 0:
                db.rollback()
                return 0
            db.commit()
            return 1
    except Exception as e:
        print(f"The error '{e}' occurred")
        if db:
            db.rollback()
        return 0
    finally:
        if db:
            db.close()


def insert_source(name: str, url: str = None, category: str = None, description: str = None) -> int:
    """Inserts a new news source into the database"""
    db = create_connection()

    if not db:
        return 0

    try:
        with db.cursor() as cursor:
            ensure_sources_table(cursor)
            cursor.execute(
                "INSERT INTO sources (name, url, category, description) VALUES (%s, %s, %s, %s) RETURNING id",
                [name, url, category, description]
            )
            source_id = cursor.fetchone()[0]
            db.commit()
            print(f"Source inserted successfully with ID: {source_id}")
            return source_id
    except psycopg.IntegrityError:
        db.rollback()
        print("Source already exists")
        # Return the existing source's ID using a fresh cursor.
        with db.cursor() as cursor:
            cursor.execute("SELECT id FROM sources WHERE name = %s", [name])
            result = cursor.fetchone()
            return result[0] if result else 0
    except Exception as e:
        print(f"The error '{e}' occurred")
        if db:
            db.rollback()
        return 0
    finally:
        if db:
            db.close()


@ttl_cache(seconds=10)
def get_all_sources() -> list:
    """Retrieves all news sources from the database"""
    db = create_connection()

    if not db:
        return []

    try:
        with db.cursor() as cursor:
            ensure_sources_table(cursor)
            cursor.execute("SELECT id, name, url, category, description FROM sources ORDER BY name")
            results = cursor.fetchall()
            return [
                {
                    'id': row[0],
                    'name': row[1],
                    'url': row[2],
                    'category': row[3],
                    'description': row[4]
                } for row in results
            ]
    except Exception as e:
        print(f"The error '{e}' occurred")
        return []
    finally:
        if db:
            db.close()


def get_user_sources(user_id: int) -> list:
    """Retrieves all sources subscribed by a specific user"""
    db = create_connection()

    if not db:
        return []

    try:
        with db.cursor() as cursor:
            ensure_users_table(cursor)
            ensure_sources_table(cursor)
            ensure_user_sources_table(cursor)

            cursor.execute("""
                SELECT s.id, s.name, s.url, s.category, s.description
                FROM sources s
                JOIN user_sources us ON s.id = us.source_id
                JOIN users u ON us.user_id = u.id
                WHERE u.id = %s
                ORDER BY s.name
            """, [user_id])

            results = cursor.fetchall()
            return [
                {
                    'id': row[0],
                    'name': row[1],
                    'url': row[2],
                    'category': row[3],
                    'description': row[4]
                } for row in results
            ]
    except Exception as e:
        print(f"The error '{e}' occurred")
        return []
    finally:
        if db:
            db.close()


def subscribe_user_to_source(user_id: int, source_id: int) -> int:
    """Subscribes a user to a specific source"""
    db = create_connection()

    if not db:
        return 0

    try:
        with db.cursor() as cursor:
            ensure_users_table(cursor)
            ensure_sources_table(cursor)
            ensure_user_sources_table(cursor)

            cursor.execute(
                "INSERT INTO user_sources (user_id, source_id) VALUES (%s, %s)",
                [user_id, source_id]
            )
            db.commit()
            print(f"User {user_id} subscribed to source {source_id}")
            return 1
    except psycopg.IntegrityError:
        db.rollback()
        print("User is already subscribed to this source")
        return 0
    except Exception as e:
        print(f"The error '{e}' occurred")
        if db:
            db.rollback()
        return 0
    finally:
        if db:
            db.close()


def unsubscribe_user_from_source(user_id: int, source_id: int) -> int:
    """Unsubscribes a user from a specific source"""
    db = create_connection()

    if not db:
        return 0

    try:
        with db.cursor() as cursor:
            ensure_user_sources_table(cursor)

            cursor.execute(
                "DELETE FROM user_sources WHERE user_id = %s AND source_id = %s",
                [user_id, source_id]
            )

            if cursor.rowcount > 0:
                db.commit()
                print(f"User {user_id} unsubscribed from source {source_id}")
                return 1
            else:
                print("No subscription found to remove")
                return 0
    except Exception as e:
        print(f"The error '{e}' occurred")
        if db:
            db.rollback()
        return 0
    finally:
        if db:
            db.close()


def is_user_subscribed_to_source(user_id: int, source_id: int) -> bool:
    """Checks if a user is subscribed to a specific source"""
    db = create_connection()

    if not db:
        return False

    try:
        with db.cursor() as cursor:
            ensure_user_sources_table(cursor)

            cursor.execute(
                "SELECT 1 FROM user_sources WHERE user_id = %s AND source_id = %s",
                [user_id, source_id]
            )

            result = cursor.fetchone()
            return result is not None
    except Exception as e:
        print(f"The error '{e}' occurred")
        return False
    finally:
        if db:
            db.close()

def insert_article(source_id, title, link, summary, published_at, description=None):
    """Insert a new article into the articles table.
    Returns article ID if inserted, None if duplicate.
    """

    try:
        with get_db_connection() as conn:
            cur = conn.cursor()

            ensure_articles_table(cur)

            cur.execute("""
                INSERT INTO articles
                    (source_id, title, link, summary, published_at, description)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (link) DO NOTHING
                RETURNING id
            """, (source_id, title, link, summary, published_at, description))

            result = cur.fetchone()

            conn.commit()

            if result:
                return result[0]

            return None

    except Exception as e:
        print(f"Error inserting article: {e}")
        raise

def get_articles_by_source(source_id, limit=10):
    """Get recent articles from a specific source"""
    try:
        with get_db_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, source_id, title, link, summary, published_at, created_at
                FROM articles
                WHERE source_id = %s
                ORDER BY published_at DESC NULLS LAST
                LIMIT %s
            """, (source_id, limit))
            return cur.fetchall()
    except Exception as e:
        print(f"Error getting articles by source: {e}")
        return []

@ttl_cache(seconds=3600)
def get_all_articles(limit=20):
    """Get recent articles from all sources for the dashboard"""
    try:
        with get_db_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT a.id, a.source_id, a.title, a.link, a.summary, a.published_at, a.created_at, s.name as source_name
                FROM articles a
                JOIN sources s ON a.source_id = s.id
                ORDER BY a.published_at DESC NULLS LAST
                LIMIT %s
            """, (limit,))
            return cur.fetchall()
    except Exception as e:
        print(f"Error getting all articles: {e}")
        return []

def get_article_by_link(link):
    """Get an article by its URL link"""
    try:
        with get_db_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, source_id, title, link, summary, published_at, created_at
                FROM articles
                WHERE link = %s
            """, (link,))
            return cur.fetchone()
    except Exception as e:
        print(f"Error getting article by link: {e}")
        return None

def update_article_summary(article_id, summary):
    """Update the summary of an existing article"""
    try:
        with get_db_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                UPDATE articles
                SET summary = %s
                WHERE id = %s
            """, (summary, article_id))
            conn.commit()

            if cur.rowcount > 0:
                # Otherwise a cached dashboard listing keeps showing the old
                # summary (e.g. "Loading...") for up to its full TTL even
                # though the real value just changed underneath it.
                try:
                    get_all_articles.clear_all()
                except Exception as cache_error:
                    # The row is already committed at this point, so a cache
                    # problem must not turn a successful update into a
                    # reported failure - worst case the dashboard shows the
                    # old summary until the TTL expires.
                    print(f"Cache clear after summary update failed: {cache_error}")

            return cur.rowcount > 0
    except Exception as e:
        print(f"Error updating article summary: {e}")
        return False

def get_db_connection():
    return create_connection()

@ttl_cache(seconds=10)
def get_sources_for_user(user_id):
    db = create_connection()

    if not db:
        # None (falsy) so ttl_cache never caches this degraded result - a
        # 10-second window of "no sources" after a transient DB hiccup.
        # The /sources route turns None into empty lists for the frontend.
        return None

    try:
        with db.cursor() as cur:

            cur.execute("""
                SELECT s.id, s.name, s.url
                FROM sources s
                JOIN user_sources us
                    ON s.id = us.source_id
                WHERE us.user_id = %s
                ORDER BY s.name
            """, (user_id,))

            subscribed = [
                {
                    "id": row[0],
                    "name": row[1],
                    "url": row[2]
                }
                for row in cur.fetchall()
            ]


            cur.execute("""
                SELECT s.id, s.name, s.url
                FROM sources s
                WHERE s.id NOT IN
                (
                    SELECT source_id
                    FROM user_sources
                    WHERE user_id = %s
                )
                ORDER BY s.name
            """, (user_id,))

            available = [
                {
                    "id": row[0],
                    "name": row[1],
                    "url": row[2]
                }
                for row in cur.fetchall()
            ]

            return {
                "subscribed": subscribed,
                "available": available
            }

    except Exception as e:
        print(e)

        return {
            "subscribed": [],
            "available": []
        }

    finally:
        db.close()



def toggle_user_source_subscription(user_id, source_id):
    """Toggle a user's subscription to a source"""
    try:
        with get_db_connection() as conn:
            cur = conn.cursor()
            # Check if the user is already subscribed
            cur.execute("""
                SELECT 1 FROM user_sources
                WHERE user_id = %s AND source_id = %s
            """, (user_id, source_id))
            if cur.fetchone():
                # User is subscribed, so unsubscribe
                cur.execute("""
                    DELETE FROM user_sources
                    WHERE user_id = %s AND source_id = %s
                """, (user_id, source_id))
                conn.commit()
                # Otherwise the sources page keeps showing the old
                # subscription state for up to the cache TTL.
                get_sources_for_user.invalidate(user_id)
                return {
                    "success": True,
                    "subscribed": False
                }  # Now unsubscribed
            else:
                # User is not subscribed, so subscribe
                cur.execute("""
                    INSERT INTO user_sources (user_id, source_id)
                    VALUES (%s, %s)
                """, (user_id, source_id))
                conn.commit()
                get_sources_for_user.invalidate(user_id)
                return {
                    "success": True,
                    "subscribed": True
                }  # Now subscribed
    except Exception as e:
        print(f"Error toggling subscription: {e}")
        return {
            "success": False
        }

def retrieve_user_id (username: str) -> int:
    """Retrieves the user ID for a given username"""
    db = create_connection()

    if not db:
        return None

    try:
        with db.cursor() as cursor:
            cursor.execute("SELECT id FROM users WHERE username = %s", [username])
            result = cursor.fetchone()
            if result:
                return result[0]
            return None
    except Exception as e:
        print(f"The error '{e}' occurred")
        return None
    finally:
        if db:
            db.close()


def retrieve_username_by_id(user_id):
    db = create_connection()

    if not db:
        return None

    try:
        with db.cursor() as cursor:
            cursor.execute(
                "SELECT username FROM users WHERE id = %s",
                [user_id]
            )

            row = cursor.fetchone()

            if row:
                return row[0]

            return None

    finally:
        db.close()

def retrieve_user_profile_by_id(user_id):
    """Retrieves the user profile and settings from the database by user ID"""
    db = create_connection()

    if not db:
        return None

    try:
        with db.cursor() as cursor:
            ensure_users_table(cursor)
            cursor.execute(
                "SELECT username, email, first_name, last_name, theme, digest_hours, notifications_enabled FROM users WHERE id = %s",
                [user_id]
            )
            row = cursor.fetchone()
            if row:
                return {
                    'username': row[0],
                    'email': row[1],
                    'first_name': row[2],
                    'last_name': row[3],
                    'theme': row[4] or 'light',
                    'digest_hours': row[5] or 48,
                    'notifications_enabled': row[6] if row[6] is not None else True
                }
            return None
    except Exception as e:
        print(f"The error '{e}' occurred")
        return None
    finally:
        if db:
            db.close()

def get_articles_for_user(
    user_id,
    limit=20,
    *,
    published_after=None,
    selected_source_ids=None,
    keyword=None,
    sort_direction="DESC"
):
    """Fetches articles for a user based on their subscribed sources."""

    if sort_direction not in ("ASC", "DESC"):
        raise ValueError("Invalid database sort direction")

    db = create_connection()

    if not db:
        return []

    try:
        with db.cursor() as cursor:

            ensure_article_feedback_table(cursor)

            # Get subscribed source IDs
            cursor.execute("""
                SELECT source_id
                FROM user_sources
                WHERE user_id = %s
            """, [user_id])

            source_ids = [row[0] for row in cursor.fetchall()]

            if not source_ids:
                return []

            if selected_source_ids:
                requested_source_ids = {
                    int(source_id)
                    for source_id in selected_source_ids
                }

                source_ids = [
                    source_id
                    for source_id in source_ids
                    if source_id in requested_source_ids
                ]

                if not source_ids:
                    return []

            query = """
                SELECT

                    a.id,
                    a.source_id,
                    a.title,
                    a.link,
                    a.summary,
                    a.published_at,

                    s.name AS source_name,

                    COUNT(*) FILTER
                    (WHERE af.reaction='like')
                    AS like_count,

                    COUNT(*) FILTER
                    (WHERE af.reaction='dislike')
                    AS dislike_count,

                    COUNT(*) FILTER
                    (WHERE af.quality='good')
                    AS good_count,

                    COUNT(*) FILTER
                    (WHERE af.quality='poor')
                    AS poor_count,

                    MAX(
                        CASE
                            WHEN af.user_id=%s
                            THEN af.reaction
                        END
                    ) AS user_reaction,

                    MAX(
                        CASE
                            WHEN af.user_id=%s
                            THEN af.quality
                        END
                    ) AS user_quality

                FROM articles a

                JOIN sources s
                    ON a.source_id=s.id

                LEFT JOIN article_feedback af
                    ON af.article_id=a.id

                WHERE a.source_id = ANY(%s)
            """

            query_params = [
                user_id,
                user_id,
                source_ids
            ]

            if published_after is not None:

                query += """
                    AND a.published_at >= %s
                """

                if getattr(
                    published_after,
                    "tzinfo",
                    None
                ) is not None:

                    published_after = (
                        published_after
                        .astimezone(timezone.utc)
                        .replace(tzinfo=None)
                    )

                query_params.append(
                    published_after
                )

            if isinstance(keyword, str) and keyword.strip():

                keyword = keyword.strip()

                query += """

                    AND (

                        POSITION(
                            LOWER(%s)
                            IN LOWER(a.title)
                        ) > 0

                        OR

                        POSITION(
                            LOWER(%s)
                            IN LOWER(
                                COALESCE(a.summary,'')
                            )
                        ) > 0

                    )

                """

                query_params.extend([
                    keyword,
                    keyword
                ])

            query += """

                GROUP BY

                    a.id,
                    a.source_id,
                    a.title,
                    a.link,
                    a.summary,
                    a.published_at,
                    s.name

            """

            query += f"""
                ORDER BY
                a.published_at
                {sort_direction}
                NULLS LAST

                LIMIT %s
            """

            query_params.append(limit)

            cursor.execute(
                query,
                query_params
            )

            articles = []

            for row in cursor.fetchall():

                articles.append({

                    "id": row[0],
                    "source_id": row[1],
                    "title": row[2],
                    "link": row[3],
                    "summary": row[4],
                    "published_at": row[5],
                    "source_name": row[6],

                    "like_count": row[7],
                    "dislike_count": row[8],
                    "good_count": row[9],
                    "poor_count": row[10],

                    "user_reaction": row[11],
                    "user_quality": row[12]

                })

            return articles

    except Exception as e:
        print(f"Error fetching articles for user: {e}")
        return []

    finally:
        if db:
            db.close()

def get_stale_sources_for_user(user_id, stale_minutes=60):
    """
    Returns RSS sources subscribed to by a user that need refreshing.
    """

    db = create_connection()

    if not db:
        return []

    try:
        with db.cursor() as cursor:

            ensure_sources_table(cursor)
            db.commit()  # DDL above needs a commit here - nothing else in this
                         # read-only function's transaction will trigger one.

            cursor.execute("""
                SELECT
                    s.id,
                    s.name,
                    s.url,
                    s.last_scraped
                FROM sources s
                JOIN user_sources us
                    ON s.id = us.source_id
                WHERE us.user_id = %s
                AND (
                    s.last_scraped IS NULL
                    OR s.last_scraped < CURRENT_TIMESTAMP - (%s * INTERVAL '1 minute')
                )
            """, (user_id, stale_minutes))

            rows = cursor.fetchall()

            return [
                {
                    "id": row[0],
                    "name": row[1],
                    "url": row[2],
                    "last_scraped": row[3]
                }
                for row in rows
            ]

    except Exception as e:
        print(f"Error getting stale sources: {e}")
        return []

    finally:
        db.close()

def update_source_last_scraped(source_id):
    """
    Updates the last scraped timestamp for a source.
    """

    db = create_connection()

    if not db:
        return False

    try:
        with db.cursor() as cursor:
            cursor.execute("""
                UPDATE sources
                SET last_scraped = CURRENT_TIMESTAMP
                WHERE id = %s
            """, (source_id,))

            db.commit()
            return cursor.rowcount > 0

    except Exception as e:
        print(f"Error updating scrape timestamp: {e}")
        return False

    finally:
        db.close()

def get_articles_needing_summary(limit=5):
    """
    Returns articles that have no summary yet.
    """

    db = create_connection()

    if not db:
        return []

    try:
        with db.cursor() as cursor:

            ensure_articles_table(cursor)
            db.commit()  # DDL above needs a commit here - nothing else in this
                         # read-only function's transaction will trigger one.

            cursor.execute("""
                SELECT id, source_id, title, link, summary, published_at, description
                FROM articles
                WHERE summary IS NULL OR  char_length(summary) < 12
                ORDER BY id
                LIMIT %s;
            """, (limit,))

            rows = cursor.fetchall()

            return [
                {
                    "id": row[0],
                    "source_id": row[1],
                    "title": row[2],
                    "link": row[3],
                    "summary": row[4],
                    "published_at": row[5],
                    "description": row[6]
                }
                for row in rows
            ]

    except Exception as e:
        print(f"Error getting articles needing summary: {e}")
        return []

    finally:
        db.close()

def get_article_feedback_counts(article_id):
    db = create_connection()

    if not db:
        return {
            "like": 0,
            "dislike": 0,
            "good": 0,
            "poor": 0
        }

    try:
        with db.cursor() as cursor:

            ensure_article_feedback_table(cursor)

            cursor.execute("""
                SELECT

                    COUNT(*) FILTER
                    (WHERE reaction='like'),

                    COUNT(*) FILTER
                    (WHERE reaction='dislike'),

                    COUNT(*) FILTER
                    (WHERE quality='good'),

                    COUNT(*) FILTER
                    (WHERE quality='poor')

                FROM article_feedback

                WHERE article_id=%s
            """, (article_id,))

            row = cursor.fetchone()

            return {
                "like": row[0],
                "dislike": row[1],
                "good": row[2],
                "poor": row[3]
            }

    finally:
        db.close()

def get_user_article_feedback(user_id, article_id):

    db = create_connection()

    if not db:
        return None

    try:

        with db.cursor() as cursor:

            ensure_article_feedback_table(cursor)

            cursor.execute("""

                SELECT reaction, quality

                FROM article_feedback

                WHERE user_id=%s
                AND article_id=%s

            """, (user_id, article_id))

            row = cursor.fetchone()

            if not row:

                return {
                    "reaction": None,
                    "quality": None
                }

            return {
                "reaction": row[0],
                "quality": row[1]
            }

    finally:
        db.close()



def save_article_feedback(
    user_id,
    article_id,
    feedback_type,
    feedback_value
):

    db = create_connection()

    if not db:
        return {
            "success": False
        }

    try:

        with db.cursor() as cursor:

            ensure_article_feedback_table(cursor)

            cursor.execute("""

                INSERT INTO article_feedback
                (
                    user_id,
                    article_id,
                    reaction,
                    quality,
                    updated_at
                )

                VALUES
                (
                    %s,
                    %s,

                    CASE
                        WHEN %s='reaction'
                        THEN %s
                        ELSE NULL
                    END,

                    CASE
                        WHEN %s='quality'
                        THEN %s
                        ELSE NULL
                    END,

                    CURRENT_TIMESTAMP
                )

                ON CONFLICT(user_id, article_id)

                DO UPDATE SET

                    reaction =
                        CASE
                            WHEN EXCLUDED.reaction IS NULL
                            THEN article_feedback.reaction
                            ELSE EXCLUDED.reaction
                        END,

                    quality =
                        CASE
                            WHEN EXCLUDED.quality IS NULL
                            THEN article_feedback.quality
                            ELSE EXCLUDED.quality
                        END,

                    updated_at=CURRENT_TIMESTAMP

            """, (

                user_id,
                article_id,

                feedback_type,
                feedback_value,

                feedback_type,
                feedback_value

            ))

            db.commit()

            return {
                "success": True,
                "counts": get_article_feedback_counts(article_id)
            }

    finally:
        db.close()