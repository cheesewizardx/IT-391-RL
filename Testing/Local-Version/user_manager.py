"""Manages user accounts and authentication"""

import re

from flask_login import UserMixin

import database as db
import bcrypt as crypto

USERNAME_MIN_LENGTH = 3
USERNAME_MAX_LENGTH = 50
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 72
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")


class user(UserMixin):
    def __init__(self, username, isLoggedIn=False):
        """Initializes a user object with a username."""
        self.username = username
        self.isLoggedIn = isLoggedIn

    # Because I'm using the username as the ID
    def get_id(self):
        """Returns the username as the user ID"""
        return str(self.username)


def normalize_username(username):
    """Returns a cleaned username string."""
    if not isinstance(username, str):
        return ""
    return username.strip()


def validate_username(username):
    """Validates a username and returns the normalized username plus an error."""
    normalized_username = normalize_username(username)

    if not normalized_username:
        return None, "Username is required"

    if len(normalized_username) < USERNAME_MIN_LENGTH:
        return None, f"Username must be at least {USERNAME_MIN_LENGTH} characters long"

    if len(normalized_username) > USERNAME_MAX_LENGTH:
        return None, f"Username must be {USERNAME_MAX_LENGTH} characters or fewer"

    if not USERNAME_PATTERN.fullmatch(normalized_username):
        return None, "Username can only contain letters, numbers, and underscores"

    return normalized_username, None


def validate_password(password):
    """Validates a password and returns an error message when invalid."""
    if not isinstance(password, str) or not password:
        return "Password is required"

    if len(password) < PASSWORD_MIN_LENGTH:
        return f"Password must be at least {PASSWORD_MIN_LENGTH} characters long"

    if len(password) > PASSWORD_MAX_LENGTH:
        return f"Password must be {PASSWORD_MAX_LENGTH} characters or fewer"

    return None


def validate_account(username, password):
    """Validates username and password values for account creation."""
    normalized_username, username_error = validate_username(username)
    if username_error:
        return None, username_error

    password_error = validate_password(password)
    if password_error:
        return None, password_error

    return normalized_username, None


def create_user(username, password):
    """Creates a new user in the database."""
    normalized_username, validation_error = validate_account(username, password)
    if validation_error:
        return None
    assert normalized_username is not None

    salt = crypto.gensalt()

    # Hashing password
    hashed_password = crypto.hashpw(password.encode('utf-8'), salt)
    return_status = db.insert_user(normalized_username, hashed_password)

    # Checking if the user was created successfully
    if return_status == 1:
        return user(normalized_username, True)
    return None


def authenticate_user(username, password):
    """Authenticates a user against the database."""
    normalized_username, username_error = validate_username(username)
    if username_error or not isinstance(password, str):
        return False
    if not password or len(password) > PASSWORD_MAX_LENGTH:
        return False
    assert normalized_username is not None

    stored_hashed_password = db.retrieve_user_password(normalized_username)

    if stored_hashed_password:
        return crypto.checkpw(password.encode('utf-8'), stored_hashed_password)
    return False


def change_password(username, current_password, new_password):
    """Changes a user's password after verifying their current password."""
    normalized_username, username_error = validate_username(username)
    if username_error:
        return False, username_error
    assert normalized_username is not None

    if not authenticate_user(normalized_username, current_password):
        return False, "Current password is incorrect"

    password_error = validate_password(new_password)
    if password_error:
        return False, password_error

    if current_password == new_password:
        return False, "New password must be different from the current password"

    salt = crypto.gensalt()
    hashed_password = crypto.hashpw(new_password.encode('utf-8'), salt)

    if db.update_user_password(normalized_username, hashed_password) == 1:
        return True, None

    return False, "Password could not be changed"


def delete_user(username, password):
    """Deletes a user account after verifying their password."""
    normalized_username, username_error = validate_username(username)
    if username_error:
        return False, username_error
    assert normalized_username is not None

    if not authenticate_user(normalized_username, password):
        return False, "Password is incorrect"

    if db.delete_user(normalized_username) == 1:
        return True, None

    return False, "Account could not be deleted"
