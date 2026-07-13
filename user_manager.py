"""Manages user accounts and authentication"""

from flask_login import UserMixin
import database as db
import bcrypt as crypto
class user(UserMixin):
    def __init__(self, username, isLoggedIn=False):
        """Initializes a user object with a username"""
        self.username = username
        self.isLoggedIn = isLoggedIn

    def get_id(self):
        """Returns the username as the user ID"""
        return str(self.username)

def create_user(username, password):
    """Creates a new user in the database"""
    # Hashing password with bcrypt
    salt = crypto.gensalt()
    hashed_password = crypto.hashpw(password.encode('utf-8'), salt)

    # Insert user into database
    return_status = db.insert_user(username, hashed_password)

    # Checking if the user was created successfully
    if return_status == 1:
        return user(username, True)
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
        return user(username, True)
    return None

