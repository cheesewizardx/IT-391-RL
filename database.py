# database.py - Simple database implementation for user management
import psycopg
import os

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
    """Ensure the users table exists with settings columns."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            username VARCHAR(50) PRIMARY KEY,
            hashed_password TEXT NOT NULL,
            email TEXT,
            first_name TEXT,
            last_name TEXT,
            theme TEXT DEFAULT 'light',
            digest_frequency TEXT DEFAULT 'daily',
            notifications_enabled BOOLEAN DEFAULT TRUE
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
                "SELECT username, email, first_name, last_name, theme, digest_frequency, notifications_enabled FROM users WHERE username = %s",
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
                    'digest_frequency': row[5] or 'daily',
                    'notifications_enabled': row[6] if row[6] is not None else True
                }
            return None
    except Exception as e:
        print(f"The error '{e}' occurred")
        return None
    finally:
        if db:
            db.close()


def update_user_settings(username: str, email: str, first_name: str, last_name: str, theme: str, digest_frequency: str, notifications_enabled: bool) -> int:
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
                    digest_frequency = %s,
                    notifications_enabled = %s
                WHERE username = %s
                """,
                [email, first_name, last_name, theme, digest_frequency, notifications_enabled, username]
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

