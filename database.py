# database.py - Simple database implementation for user management
from datetime import timezone
import os

import psycopg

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



def ensure_sources_table(cursor):
    """Ensure the sources table exists."""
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


def ensure_user_text_entries_table(cursor):
    """Ensure the table for user-created text entries exists."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_text_entries (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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


def insert_text(text : str) -> int:
    """Inserts text into the database, 1 if successful, 0 if not"""
    db = create_connection()
    if db is None:
        return 0
    try:
        with db.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS testing (
                    words VARCHAR(100)
                )
            """)
            cursor.execute("INSERT INTO testing (words) VALUES (%s)", [text])
            db.commit()
    except psycopg.Error as e:
        print(f"The error '{e}' occurred")
        if db:
            db.rollback()
        return 0
    except Exception as e:
        print(f"The error '{e}' occurred")
        if db:
            db.rollback()
        return 0
    finally:
        if db:
            db.close()
    return 1


def retrieve_text() -> list:
    """Retrieves all stored entries from the database"""
    db = create_connection()
    if db is None:
        return []
    try:
        with db.cursor() as cursor:
            cursor.execute("SELECT words FROM testing")
            return cursor.fetchall()
    except psycopg.Error as e:
        print(f"The error '{e}' occurred")
        return []
    except Exception as e:
        print(f"The error '{e}' occurred")
        return []
    finally:
        if db:
            db.close()


def insert_user_text_entry(user_id: int, title: str, content: str) -> int:
    """Insert a text entry belonging to a user."""
    db = create_connection()
    if db is None:
        return 0

    try:
        with db.cursor() as cursor:
            ensure_user_text_entries_table(cursor)
            cursor.execute(
                "INSERT INTO user_text_entries (user_id, title, content) VALUES (%s, %s, %s)",
                [user_id, title, content]
            )
            db.commit()
            return 1
    except Exception as e:
        print(f"The error '{e}' occurred")
        db.rollback()
        return 0
    finally:
        db.close()


def get_user_text_entries(user_id: int) -> list:
    """Retrieve a user's text entries, newest first."""
    db = create_connection()
    if db is None:
        return []

    try:
        with db.cursor() as cursor:
            ensure_user_text_entries_table(cursor)
            db.commit()
            cursor.execute(
                """
                SELECT id, title, content, created_at
                FROM user_text_entries
                WHERE user_id = %s
                ORDER BY created_at DESC, id DESC
                """,
                [user_id]
            )
            return [
                {
                    'id': row[0],
                    'title': row[1],
                    'content': row[2],
                    'created_at': row[3]
                }
                for row in cursor.fetchall()
            ]
    except Exception as e:
        print(f"The error '{e}' occurred")
        return []
    finally:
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

def insert_article(source_id, title, link, summary, published_at):
    """Insert a new article into the articles table.
    Returns article ID if inserted, None if duplicate.
    """

    try:
        with get_db_connection() as conn:
            cur = conn.cursor()

            cur.execute("""
                INSERT INTO articles
                    (source_id, title, link, summary, published_at)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (link) DO NOTHING
                RETURNING id
            """, (source_id, title, link, summary, published_at))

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
                ORDER BY published_at DESC
                LIMIT %s
            """, (source_id, limit))
            return cur.fetchall()
    except Exception as e:
        print(f"Error getting articles by source: {e}")
        return []

def get_all_articles(limit=20):
    """Get recent articles from all sources for the dashboard"""
    try:
        with get_db_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT a.id, a.source_id, a.title, a.link, a.summary, a.published_at, a.created_at, s.name as source_name
                FROM articles a
                JOIN sources s ON a.source_id = s.id
                ORDER BY a.published_at DESC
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
            return cur.rowcount > 0
    except Exception as e:
        print(f"Error updating article summary: {e}")
        return False

def get_db_connection():
    return create_connection()

def get_sources_for_user(user_id):
    db = create_connection()

    if not db:
        return {
            "subscribed": [],
            "available": []
        }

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
            # Get the user's subscribed source IDs
            cursor.execute("""
                SELECT source_id FROM user_sources WHERE user_id = %s
            """, [user_id])
            source_ids = [row[0] for row in cursor.fetchall()]

            if not source_ids:
                return []  # User has no subscriptions

            if selected_source_ids:
                # Only keep requested sources that belong to this user's subscriptions.
                requested_source_ids = {int(source_id) for source_id in selected_source_ids}
                source_ids = [
                    source_id for source_id in source_ids
                    if source_id in requested_source_ids
                ]

                if not source_ids:
                    return []

            # Build the existing query, adding the time condition only when requested.
            query = """
                SELECT a.id, a.source_id, a.title, a.link, a.summary, a.published_at, s.name as source_name
                FROM articles a
                JOIN sources s ON a.source_id = s.id
                WHERE a.source_id = ANY(%s)
            """
            query_params = [source_ids]

            if published_after is not None:
                query += " AND a.published_at >= %s"

                # published_at is stored as a timezone-naive UTC timestamp.
                # Remove timezone information after converting the cutoff to UTC.
                if getattr(published_after, "tzinfo", None) is not None:
                    published_after = published_after.astimezone(timezone.utc).replace(tzinfo=None)

                query_params.append(published_after)

            if isinstance(keyword, str) and keyword.strip():
                # Search cached titles and summaries without treating %, _ or other
                # user input as SQL wildcard syntax.
                keyword = keyword.strip()
                query += """
                    AND (
                        POSITION(LOWER(%s) IN LOWER(a.title)) > 0
                        OR POSITION(LOWER(%s) IN LOWER(COALESCE(a.summary, ''))) > 0
                    )
                """
                query_params.extend([keyword, keyword])

            # sort_direction is safe to insert because it was checked above.
            query += f" ORDER BY a.published_at {sort_direction} NULLS LAST LIMIT %s"
            query_params.append(limit)

            cursor.execute(query, query_params)

            articles = [
                {
                    'id': row[0],
                    'source_id': row[1],
                    'title': row[2],
                    'link': row[3],
                    'summary': row[4],
                    'published_at': row[5],
                    'source_name': row[6]
                }
                for row in cursor.fetchall()
            ]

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

def get_articles_needing_summary():
    """
    Returns articles that have no summary yet.
    """

    db = create_connection()

    if not db:
        return []

    try:
        with db.cursor() as cursor:

            cursor.execute("""
                SELECT *
                FROM articles
                WHERE summary IS NULL OR  char_length(summary) < 12
                LIMIT 5;
            """)

            rows = cursor.fetchall()

            return [
                {
                    "id": row[0],
                    "source_id": row[1],
                    "title": row[2],
                    "link": row[3],
                    "summary": row[4],
                    "published_at": row[5]
                }
                for row in rows
            ]

    except Exception as e:
        print(f"Error getting articles needing summary: {e}")
        return []

    finally:
        db.close()
