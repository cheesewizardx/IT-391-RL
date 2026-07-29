from datetime import timedelta

from flask import Flask, jsonify, render_template, url_for, request
from flask_login import login_user, login_required, logout_user, current_user
import flask_login
import requests 
from bs4 import BeautifulSoup
from google import genai
import os
from dotenv import load_dotenv

import article_filters as filters
import database as db
import user_manager as manager

load_dotenv()
client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY", ""))

app = Flask(__name__)
app.secret_key = "SuperSecretKey" # TODO: probably should be changed
# Login manager settings and initialization
login_manager = flask_login.LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
app.permanent_session_lifetime = timedelta(minutes=30)

# For a first demo, use RSS instead of scraping full article pages.
RSS_SOURCES = [
    {"name": "BBC", "url": "https://feeds.bbci.co.uk/news/rss.xml"},
    #{"name": "NYT", "url": "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml"},
]


def get_available_source_names():
    """Gets the source names used by the filter and future dropdown."""
    # Developers only need to add a new entry to RSS_SOURCES above.
    return [source["name"] for source in RSS_SOURCES]


def get_article_text(url):
    response = requests.get(url, headers={"User-Agent": "TinyLocalNewsApp/1.0"}, timeout=10)
    soup = BeautifulSoup(response.text, "html.parser")
    paragraphs = soup.find_all("p")
    return " ".join(p.get_text(strip=True) for p in paragraphs)[:3000]

def summarize(article_text):
    try:
        response = client.models.generate_content(
            model="gemini-3.1-flash-lite",
            contents=f"Summarize in 1-2 sentences: {article_text}"
        )
        return response.text
    except Exception as e:
        print(f"Summarize failed: {e}")
        return "Summary unavailable."
RSS_URLS = [
    "https://feeds.bbci.co.uk/news/rss.xml",
    "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml",
]

def fetch_headlines(time_range="all", sort_order="default", keyword="", source_name="all"):
    headers = {
        "User-Agent": "TinyLocalNewsApp/1.0"
    }
    all_items = []
    
    # Download each configured RSS feed and combine its articles into one list.
    for source in RSS_SOURCES:
        try:
            response = requests.get(source["url"], headers=headers, timeout=10)
            response.raise_for_status()
        except requests.RequestException as exc:
            print(f"Failed: {source['url']} — {exc}")
            continue

        soup = BeautifulSoup(response.text, "xml")

        # For now, only use the first 10 items returned by each RSS source.
        for item in soup.find_all("item")[:10]:
            title_tag = item.find("title")
            link_tag = item.find("link")
            link= link_tag.get_text(strip=True) if link_tag else "#"
            published_at = filters.parse_publication_date(item)

            # Save the basic article details first. The summary is added after filtering.
            all_items.append({
                "title": title_tag.get_text(strip=True) if title_tag else "No title",
                "link":link,
                "source": source["name"],
                "published_at": published_at.isoformat() if published_at else None
            })

    # Remove articles outside the selected time range or source before slower work.
    filtered_items = filters.filter_by_time(all_items, time_range)
    filtered_items = filters.filter_by_source(filtered_items, source_name)

    # The RSS feed order stays unchanged unless the URL asks for date sorting.
    if sort_order == "newest":
        filtered_items = filters.sort_by_newest(filtered_items)
    elif sort_order == "oldest":
        filtered_items = filters.sort_by_oldest(filtered_items)

    # Only scrape and summarize articles that survived the filter.
    # This avoids wasting article requests and Gemini calls on excluded articles.
    for item in filtered_items:
        item["summary"] = summarize(get_article_text(item["link"]))

    # Keyword search runs after summaries exist so it can search both fields.
    return filters.filter_by_keyword(filtered_items, keyword)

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
        data = request.get_json(silent=True) or {}
        username = data.get("username")
        password = data.get("password")
        
        if manager.authenticate_user(username, password):
            normalized_username, _ = manager.validate_username(username)
            assert normalized_username is not None
            user = manager.user(normalized_username, True)
            login_user(user)
            return jsonify({"redirect": url_for("home")})
        return jsonify({"error": "Invalid username or password"}), 401
    return render_template("login.html")

@app.route("/login/create", methods=["POST"])
def create_user():
    data = request.get_json(silent=True) or {}
    username = data.get("username")
    password = data.get("password")

    normalized_username, validation_error = manager.validate_account(username, password)
    if validation_error:
        return jsonify({"error": validation_error}), 400

    if manager.create_user(normalized_username, password):
        return jsonify({"message": "User created successfully"}), 201
    return jsonify({"error": "Username already exists or account could not be created"}), 400

@app.route("/account/password", methods=["POST"])
@login_required
def change_password():
    data = request.get_json(silent=True) or {}
    success, error = manager.change_password(
        current_user.username,
        data.get("current_password"),
        data.get("new_password")
    )

    if success:
        return jsonify({"message": "Password changed successfully"})

    status_code = 401 if error == "Current password is incorrect" else 400
    return jsonify({"error": error}), status_code

@app.route("/account/delete", methods=["POST"])
@login_required
def delete_account():
    data = request.get_json(silent=True) or {}
    username = current_user.username
    success, error = manager.delete_user(username, data.get("password"))

    if success:
        logout_user()
        return jsonify({"message": "Account deleted successfully", "redirect": url_for("login")})

    status_code = 401 if error == "Password is incorrect" else 400
    return jsonify({"error": error}), status_code

@app.route("/logout", methods=["POST"])
def logout():
    logout_user()
    return jsonify({"redirect": url_for("login")})

@app.route("/")
@login_required
def home():
    return render_template("index.html")

@app.route("/api/news/sources")
def api_news_sources():
    """Returns source names for the future filter dropdown."""
    return jsonify({"sources": ["all", *get_available_source_names()]})


@app.route("/api/news")
def api_news():
    # Read options from URLs like:
    # /api/news?time=48h&sort=newest&keyword=japan&source=BBC
    # Missing options use the defaults so older callers still work.
    time_range = request.args.get("time", "all")
    sort_order = request.args.get("sort", "default")
    keyword = request.args.get("keyword", "")
    source_name = request.args.get("source", "all").strip() or "all"

    # this should not happen when using the UI, only when manually typing URL
    # Return a useful 400 response instead of silently accepting a typo.
    if time_range not in filters.SUPPORTED_TIME_FILTERS:
        return jsonify({"error": filters.INVALID_TIME_FILTER_MESSAGE}), 400
        
     # this should not happen when using the UI, only when manually typing URL
    if sort_order not in filters.SUPPORTED_SORT_ORDERS:
        return jsonify({"error": filters.INVALID_SORT_MESSAGE}), 400

    available_sources = get_available_source_names()
    source_is_available = any(
        source_name.casefold() == available_source.casefold()
        for available_source in available_sources
    )
    if source_name.casefold() != "all" and not source_is_available:
        return jsonify({
            "error": "Invalid source",
            "available_sources": ["all", *available_sources]
        }), 400

    # Fetch, filter, sort, search, and return the final article list as JSON.
    return jsonify(fetch_headlines(time_range, sort_order, keyword, source_name))

@app.route("/api/text", methods=["POST"])
def api_text():
    data = request.get_json(silent=True) or {}
    text = data.get("text")
    return jsonify(insert_text(text))


if __name__ == "__main__":
    app.run(debug=True)
