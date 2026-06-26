import psycopg

def insert_text(text : str) -> int:
    """Inserts text into the database, 1 if successful, 0 if not"""
    # Placeholder implementation - replace with actual database insertion logic
    db = create_connection()
    if db is None:
        return 0
    try:
        with db.cursor() as cursor:
            cursor.execute("INSERT INTO testing (words) VALUES (%s)", [text])
            db.commit()
            print("Query executed successfully")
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
