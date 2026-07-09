# database.py - Simple database implementation for user management
import psycopg
from psycopg import sql
import os

def create_connection():
    """Create a database connection"""
    try:
        # For Google Cloud SQL, use environment variables or default to localhost for local development
        db_name = os.environ.get('DB_NAME', 'Website_Testing')
        db_user = os.environ.get('DB_USER', 'postgres')
        db_password = os.environ.get('DB_PASSWORD', '')  # Use environment variable in production
        instance_connection_name = os.environ.get('INSTANCE_CONNECTION_NAME')  # For Cloud Run, this would be your instance connection name
        
        # If we have an instance connection name, use Cloud SQL Unix socket connection
        if instance_connection_name:
            db_host = f"/cloudsql/{instance_connection_name}"
        else:
            # Default to localhost for local development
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
    
def insert_user(username: str, hashed_password: bytes) -> int:
    """Inserts a new user into the database"""
    db = create_connection()

    if not db:
        return 0
    
    try:
        with db.cursor() as cursor:
            # Create users table if it doesn't exist
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    username VARCHAR(50) PRIMARY KEY,
                    hashed_password TEXT NOT NULL
                )
            """)

            # Insert new user - store the bytes as a string representation
            cursor.execute(
                "INSERT INTO users VALUES (%s, %s)",
                [username, hashed_password.decode('utf-8')]
            )
            db.commit()
            print("User inserted successfully")
            return 1
    except psycopg.IntegrityError:
        # Username already exists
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
                # Return as bytes for bcrypt - decode the text back to bytes
                return result[0].encode('utf-8')  # Return as bytes for bcrypt
            return None
    except Exception as e:
        print(f"The error '{e}' occurred")
        return None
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
            # Create testing table if it doesn't exist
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

