from datetime import timedelta

from flask import Flask, jsonify, render_template, url_for, redirect, request
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
import flask_login
import requests 
from bs4 import BeautifulSoup
import database as db
import user_manager as manager
import bcrypt as crypto

app = Flask(__name__)
app.secret_key = "SuperSecretKey" # TODO: probably should be changed
# Login manager settings and initialization
login_manager = flask_login.LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
app.permanent_session_lifetime = timedelta(minutes=30)

# For a first demo, use RSS instead of scraping full article pages.
RSS_URLS = [
    "https://feeds.bbci.co.uk/news/rss.xml",
    "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml",
]

def fetch_headlines():
    headers = {
        "User-Agent": "TinyLocalNewsApp/1.0"
    }
    for RSS_URL in RSS_URLS:
        try:
            response = requests.get(RSS_URL, headers=headers, timeout=10)
            response.raise_for_status()
        except requests.RequestException as exc:
            return [{"title": f"Error fetching news: {exc}", "link": "#"}]

    soup = BeautifulSoup(response.text, "html.parser")

    items = []
    for item in soup.find_all("item")[:10]:
        title_tag = item.find("title")
        link_tag = item.find("link")

        title = title_tag.get_text(strip=True) if title_tag else "No title"
        link = link_tag.get_text(strip=True) if link_tag else "#"

        items.append({
            "title": title,
            "link": link
        })

    return items

def insert_user(username, password):
    # This function would be used to create new users
    pass

def insert_text(text):
    # This function would be used to store text entries
    pass

def get_user_text(username):
    # This function would retrieve user's text entries
    return []

def get_all_text():
    # This function would retrieve all text entries
    return []

def get_user_news(username):
    # This function would retrieve personalized news for a user
    return fetch_headlines()

class user(UserMixin):
    def __init__(self, username):
        self.username = username

    def get_id(self):
        return str(self.username)

def verify_user(username, password):
    """Verifies user credentials and returns user object if valid"""
    stored_hashed_password = db.retrieve_user_password(username)

    if stored_hashed_password:
        if crypto.checkpw(password.encode('utf-8'), stored_hashed_password):
            return user(username)
    return None

# Main route - shows home page to non-logged-in users
@app.route('/')
def home():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('home.html')

# Dashboard route - only accessible to logged-in users
@app.route('/dashboard')
@login_required
def dashboard():
    # Get user's personalized news
    user_news = get_user_news(current_user.username)
    # Get user's text entries
    user_text = get_user_text(current_user.username)

    return render_template('index.html',
                         news=user_news,
                         text_entries=user_text,
                         username=current_user.username)

# Login route
@app.route('/login')
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('login.html')

# Login submit endpoint
@app.route('/login/submit', methods=['POST'])
def login_submit():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    # Verify user credentials (this would be more robust in production)
    user_obj = verify_user(username, password)
    if user_obj:
        login_user(user_obj)
        return jsonify({'redirect': url_for('dashboard')})
    else:
        return jsonify({'error': 'Invalid credentials'}), 401

# Create user endpoint
@app.route('/login/create', methods=['POST'])
def create_user():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    # Create new user (this would be more robust in production)
    try:
        manager.create_user(username, password)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

# Logout endpoint
@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

# Route for the index page (for logged-in users)
@app.route('/index')
@login_required
def index():
    # Get user's personalized news
    user_news = get_user_news(current_user.username)
    # Get user's text entries
    user_text = get_user_text(current_user.username)

    return render_template('index.html',
                         news=user_news,
                         text_entries=user_text,
                         username=current_user.username)

# Route for the home page (default page for non-logged-in users)
@app.route('/home')
def default_home():
    return render_template('home.html')

# TODO: Should place closer to login_manager initialization in full product(?)
@login_manager.user_loader
def load_user(username):
    data = db.retrieve_user_password(username)
    # return user if exists
    if data:
        return verify_user(username, data)
    return None

if __name__ == '__main__':
    app.run(debug=True)