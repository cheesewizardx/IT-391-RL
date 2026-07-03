# app.py - Main application file for the news dashboard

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
    try:
        response = requests.get(RSS_URLS[0], headers=headers, timeout=10)
        response.raise_for_status()
    except requests.RequestException as exc:
        return [{"title": f"Error fetching news: {exc}", "link": "#"}]

    soup = BeautifulSoup(response.text, "xml")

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

def get_user_news(username):
    # This would retrieve personalized news for a user
    return fetch_headlines()

# Main route - shows home page to non-logged-in users
@app.route('/')
def home():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('home.html')

# Registration route
@app.route('/register', methods=['GET'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('register.html')

# Handle registration form submission
@app.route('/register', methods=['POST'])
def handle_register():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    # Validate input
    if not username or not password:
        return jsonify({'error': 'Username and password are required'}), 400

    if len(password) < 6:
        return jsonify({'error': 'Password must be at least 6 characters long'}), 400
    try:
        # Create user using your existing user manager
        new_user = manager.create_user(username, password)

        if new_user:
            return jsonify({'success': True})
        else:
            return jsonify({'error': 'Username already exists or registration failed'}), 400

    except Exception as e:
        return jsonify({'error': str(e)}), 400

# Dashboard route - only accessible to logged-in users
@app.route('/dashboard')
@login_required
def dashboard():
    # Get user's personalized news
    user_news = get_user_news(current_user.username)
    return render_template('index.html',
                         news=user_news,
                         username=current_user.username)

# Login route
@app.route('/login', methods=['GET'])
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

    # Verify user credentials
    user_obj = manager.verify_user(username, password)
    if user_obj:
        login_user(user_obj)
        return jsonify({'redirect': url_for('dashboard')})
    else:
        return jsonify({'error': 'Invalid credentials'}), 401

# Create user endpoint (this is for the existing functionality in your app)
@app.route('/login/create', methods=['POST'])
def create_user():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    # Create new user using manager
    try:
        result = manager.create_user(username, password)
        if result:
            return jsonify({'success': True})
        else:
            return jsonify({'error': 'Username already exists'}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 400

# Logout endpoint
@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

# TODO: Should place closer to login_manager initialization in full product(?)
@login_manager.user_loader
def load_user(username):
    data = db.retrieve_user_password(username)
    # return user if exists
    if data:
        return manager.verify_user(username, data)
    return None

if __name__ == '__main__':
    app.run(debug=True)