"""Manages user accounts and authentication"""

from flask_login import UserMixin
import database as db
import bcrypt as crypto

class user(UserMixin):
    def __init__(self, username, user_id=None, isLoggedIn=False):
        """Initializes a user object with a username"""
        self.id = user_id if user_id is not None else db.retrieve_user_id(username)
        self.username = username
        self.isLoggedIn = isLoggedIn

    def get_id(self):
        """Returns the user ID"""
        return str(self.id)


def create_user(username, password, email=None, first_name=None, last_name=None):
    """Creates a new user in the database"""
    salt = crypto.gensalt()
    hashed_password = crypto.hashpw(password.encode('utf-8'), salt)

    return_status = db.insert_user(username, hashed_password, email, first_name, last_name)

    if return_status == 1:
        return user(username, isLoggedIn=True)
    return None


def authenticate_user(username, password):
    """Authenticates a user against the database"""
    stored_hashed_password = db.retrieve_user_password(username)

    if stored_hashed_password:
        if isinstance(password, str):
            password = password.encode('utf-8')

        if crypto.checkpw(password, stored_hashed_password):
            return True

    return False
    
def verify_user(username, password):
    """Verifies user credentials and returns user object if valid"""
    if authenticate_user(username, password):
        return user(username, isLoggedIn=True)
    return None


def get_user_profile(username):
    """Retrieves user profile and settings"""
    return db.retrieve_user_profile(username)


def update_user_settings(username, email, first_name, last_name, theme, digest_hours, notifications_enabled):
    """Updates the user's stored settings"""
    return db.update_user_settings(username, email, first_name, last_name, theme, digest_hours, notifications_enabled)

def get_user_name(username):
    """Loads a user from the database for Flask-Login"""
    profile = db.retrieve_user_profile(username)

    if profile:
        return user(username, isLoggedIn=True)

    return None

def get_user_id(username):
    """Retrieves the user ID for a given username"""
    return db.retrieve_user_id(username)

def set_user_id(username):
    """Sets the user ID for a given username"""
    user_id = db.retrieve_user_id(username)
    if user_id:
        return user_id
    return None

def get_user_name_by_id(user_id):
    """Retrieves the username for a given user ID"""
    profile = db.retrieve_user_profile_by_id(user_id)

    if profile:
        return profile.get('username')

    return None

def get_user_by_id(user_id):
    username = db.retrieve_username_by_id(user_id)

    if username:
        return user(username, user_id, isLoggedIn=True)

    return None

def get_user_news(username):
    """Fetches personalized news for a user based on their settings"""
    profile = db.retrieve_user_profile(username)

    if not profile:
        return []

    digest_hours = profile.get('digest_hours', 48)
    notifications_enabled = profile.get('notifications_enabled', True)

    if not notifications_enabled:
        return []

    # Fetch articles from the database based on user's settings
    articles = db.get_articles_for_user(username, digest_hours)

    return articles

