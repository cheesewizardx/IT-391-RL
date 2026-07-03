# database.py - Simple database implementation for user management
import psycopg2 as psycopg
from psycopg2 import sql
import os
def create_connection():
    """Create a database connection"""
    try:
        conn = psycopg.connect(
            dbname="Website_Testing",
            user="postgres",
            password="",  # You should use environment variables in production
            host="localhost",
            port="5432"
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

            # Insert new user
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
            cursor.execute("INSERT INTO testing (words) VALUES (%s)", [text])
            db.commit()
    except psycopg.Error as e:
        print(f"The error '{e}' occurred")
        return 0
    return 1

def retrieve_text() -> list:
    """Retrieves all stored entries from the database"""
    db = create_connection()
    if db is None:
        return 0
    try:
        with db.cursor() as cursor:
            cursor.execute("SELECT words FROM testing")
            return cursor.fetchall()
    except psycopg.Error as e:
        print(f"The error '{e}' occurred")
        return []

