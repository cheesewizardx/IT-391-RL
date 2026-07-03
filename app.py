from datetime import timedelta

from flask import Flask, jsonify, render_template, url_for, redirect, request
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
import flask_login
import requests 
from bs4 import BeautifulSoup
import database as db
import user_manager as manager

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

def insert_text(text):
    """Inserts text into the database, the returns all stored entries"""
    print(f"Inserting text: {text}")
    db.insert_text(text)

    return db.retrieve_text()

# TODO: Should place closer to login_manager initialization in full product(?)
@login_manager.user_loader
def load_user(username):
    data = db.retrieve_user_password(username)
    # return user if exists
    if data:
        return manager.user(username, True)
    return None

# TODO: Consider commenting the app routes?

@app.route("/login/submit", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        data = request.get_json(silent=True)
        username = data.get("username")
        password = data.get("password")
        
        if manager.authenticate_user(username, password):
            user = manager.user(username, True)
            login_user(user)
            return jsonify({"redirect": url_for("home")})
        return jsonify({"error": "Invalid username or password"}), 401
    return render_template("login.html")

@app.route("/login/create", methods=["POST"])
def create_user():
    data = request.get_json(silent=True)
    username = data.get("username")
    password = data.get("password")
    if manager.create_user(username, password):
        return jsonify({"message": "User created successfully"}), 201
    return jsonify({"error": "Error creating user"}), 400

@app.route("/logout", methods=["POST"])
def logout():
    logout_user()
    return jsonify({"redirect": url_for("login")})

@app.route("/")
@login_required
def home():
    return render_template("index.html")

@app.route("/api/news")
def api_news():
    return jsonify(fetch_headlines())

@app.route("/api/text", methods=["POST"])
def api_text():
    data = request.get_json(silent=True)
    text = data.get("text")
    return jsonify(insert_text(text))


if __name__ == "__main__":
    app.run(debug=True)