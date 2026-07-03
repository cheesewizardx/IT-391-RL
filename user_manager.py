"""Manages user accounts and authentication"""

from flask_login import UserMixin, LoginManager

import database as db
import bcrypt as crypto
# TODO: decide if need to user sqlalchemy://username:password@localhost:5432/mydatabase

class user (UserMixin): 
    def __init__(self, username, isLoggedIn = False):
        """Initializes a user object with a username and sets the login status to False"""
        self.username = username
        self.isLoggedIn = False

    # Because I'm using the username as the ID
    def get_id(self):
        """Returns the username as the user ID"""
        return str(self.username)

def create_user(username, password):
    """Creates a new user in the database"""
    salt = crypto.gensalt()

    # Hashing password
    hashed_password = crypto.hashpw(password.encode('utf-8'), salt)
    return_status = db.insert_user(username, hashed_password)

    # Checking if the user was created successfully
    if return_status == 1:
        return user(username, True)
    return None

def authenticate_user(username,password):
    """Authenticates a user against the database"""

    stored_hashed_password = db.retrieve_user_password(username)

    if stored_hashed_password:
        return crypto.checkpw(password.encode('utf-8'), stored_hashed_password)
    return False
    
def verify_user(username, password):
    """Verifies user credentials and returns user object if valid"""
    if authenticate_user(username, password):
        return user(username, True)
    return None

