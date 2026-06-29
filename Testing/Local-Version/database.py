"""File for database operations using psycopg"""

import psycopg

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


def create_connection():
    """
    Create a database connection and return it
    """
    try:
        # TODO: Replace these values with your database credentials
        conn = psycopg.connect(
            dbname="Website_Testing",
            user="postgres",
            password="",
            host="localhost",
            port="5432"
        )
        print("Connection to PostgreSQL successful")
        return conn
    except psycopg.OperationalError as e:
        print(f"The error '{e}' occurred")
        return None
    
def insert_user(username: str, hashed_password: str) -> int:
    """Inserts a new user into the database"""
    db = create_connection()

    if db is None:
        return 0
    
    try:
        with db.cursor() as cursor:
            cursor.execute("INSERT INTO users VALUES (%s, %s)", [username, hashed_password.decode('utf-8')])
            db.commit()
            print("User inserted successfully")
    except psycopg.Error as e:
        print(f"The error '{e}' occurred")
        return 0
    
    return 1

def retrieve_user_password(username: str) -> str:
    """Retrieves the hashed password for a given username from the database"""
    db = create_connection()

    if db is None:
        return None
    
    try:
        with db.cursor() as cursor:
            cursor.execute("SELECT hashed_password FROM users WHERE username = %s", [username])
            result = cursor.fetchone()
            if result:
                return result[0].encode('utf-8')
            else:
                return None 
    except psycopg.Error as e:
        print(f"The error '{e}' occurred")
        return None

