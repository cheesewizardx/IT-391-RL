from datetime import datetime, timedelta, timezone
import os

from bs4 import BeautifulSoup
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, url_for
from flask_login import login_required, login_user, logout_user, current_user
import flask_login
from google import genai
import requests

import article_filters as filters
import database as db
import user_manager as manager


# Load variables from the .env file before creating external clients.
load_dotenv()

gemini_api_key = os.environ.get("GEMINI_API_KEY", "")
client = genai.Client(api_key=gemini_api_key)


app = Flask(__name__)

# Use an environment variable in production.
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "SuperSecretKey")

# Login manager initialization.
login_manager = flask_login.LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

app.permanent_session_lifetime = timedelta(minutes=30)


# RSS sources used by the original news API.
RSS_SOURCES = [
    {
        "name": "BBC",
        "url": "https://feeds.bbci.co.uk/news/rss.xml"
    },
    # {
    #     "name": "NYT",
    #     "url": "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml"
    # },
]


def get_available_source_names():
    """Return the names of the configured RSS sources."""
    return [source["name"] for source in RSS_SOURCES]


def get_article_text(url):
    """Download readable paragraph text from an article page."""

    if not url or url == "#":
        return ""

    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": "TinyLocalNewsApp/1.0"
            },
            timeout=10
        )
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        paragraphs = soup.find_all("p")

        return " ".join(
            paragraph.get_text(" ", strip=True)
            for paragraph in paragraphs
        )[:3000]

    except requests.RequestException as error:
        print(f"Article download failed for {url}: {error}")
        return ""


def summarize(article_text):
    """Generate a short Gemini summary for an article."""

    if not article_text.strip():
        return "Summary unavailable."

    if not gemini_api_key:
        print("GEMINI_API_KEY is not configured.")
        return "Summary unavailable."

    try:
        response = client.models.generate_content(
            model="gemini-3.1-flash-lite",
            contents=(
                "Summarize the following news article in 1-2 sentences:\n\n"
                f"{article_text}"
            )
        )

        summary_text = getattr(response, "text", None)

        if summary_text:
            return summary_text.strip()

        return "Summary unavailable."

    except Exception as error:
        print(f"Summarize failed: {error}")
        return "Summary unavailable."


def fetch_headlines(
    time_range="all",
    sort_order="default",
    keyword="",
    source_name="all"
):
    """Download, filter, summarize, and return RSS headlines."""

    headers = {
        "User-Agent": "TinyLocalNewsApp/1.0"
    }

    all_items = []

    for source in RSS_SOURCES:
        try:
            response = requests.get(
                source["url"],
                headers=headers,
                timeout=10
            )
            response.raise_for_status()

        except requests.RequestException as error:
            print(f"Failed to fetch {source['url']}: {error}")
            continue

        soup = BeautifulSoup(response.text, "xml")

        # Limit the demo to the first ten articles from each source.
        for rss_item in soup.find_all("item")[:10]:
            title_tag = rss_item.find("title")
            link_tag = rss_item.find("link")

            link = (
                link_tag.get_text(strip=True)
                if link_tag
                else "#"
            )

            published_at = filters.parse_publication_date(rss_item)

            all_items.append({
                "title": (
                    title_tag.get_text(strip=True)
                    if title_tag
                    else "No title"
                ),
                "link": link,
                "source": source["name"],
                "published_at": (
                    published_at.isoformat()
                    if published_at
                    else None
                )
            })

    # Filter before performing slower article scraping and summarization.
    filtered_items = filters.filter_by_time(
        all_items,
        time_range
    )

    filtered_items = filters.filter_by_source(
        filtered_items,
        source_name
    )

    if sort_order == "newest":
        filtered_items = filters.sort_by_newest(filtered_items)

    elif sort_order == "oldest":
        filtered_items = filters.sort_by_oldest(filtered_items)

    for item in filtered_items:
        article_text = get_article_text(item["link"])
        item["summary"] = summarize(article_text)

    return filters.filter_by_keyword(
        filtered_items,
        keyword
    )


def insert_text(text):
    """Insert text into the testing table and return all stored entries."""

    if not isinstance(text, str) or not text.strip():
        return []

    cleaned_text = text.strip()

    print(f"Inserting text: {cleaned_text}")
    db.insert_text(cleaned_text)

    return db.retrieve_text()


def get_logged_in_user_id():
    """Return the database ID for the currently logged-in user."""

    if not current_user.is_authenticated:
        return None

    # In this project, Flask-Login stores the username as the user ID.
    username = current_user.get_id()

    return db.retrieve_user_id(username)


def parse_dashboard_source_ids(source_value):
    """Parse a source filter such as '1-2-7' into integer IDs."""

    if not source_value or source_value == "all":
        return None

    source_ids = []

    for value in source_value.split("-"):
        if value.isdigit():
            source_ids.append(int(value))

    return source_ids or None


@login_manager.user_loader
def load_user(username):
    """Load a Flask-Login user from the database."""

    password_hash = db.retrieve_user_password(username)

    if password_hash:
        return manager.user(username, True)

    return None


@app.route("/login/submit", methods=["GET", "POST"])
def login():
    """Display the login page or authenticate submitted credentials."""

    if request.method == "POST":
        data = request.get_json(silent=True) or {}

        username = str(data.get("username", "")).strip()
        password = str(data.get("password", ""))

        if not username or not password:
            return jsonify({
                "error": "Username and password are required."
            }), 400

        if manager.authenticate_user(username, password):
            user = manager.user(username, True)

            login_user(user)

            return jsonify({
                "redirect": url_for("home")
            })

        return jsonify({
            "error": "Invalid username or password"
        }), 401

    return render_template("login.html")


@app.route("/login/create", methods=["POST"])
def create_user():
    """Create a new application user."""

    data = request.get_json(silent=True) or {}

    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))

    if not username or not password:
        return jsonify({
            "error": "Username and password are required."
        }), 400

    if manager.create_user(username, password):
        return jsonify({
            "message": "User created successfully"
        }), 201

    return jsonify({
        "error": "Error creating user"
    }), 400


@app.route("/logout", methods=["GET", "POST"])
@login_required
def logout():
    """Log the current user out."""

    logout_user()

    # A normal link performs GET, while JavaScript callers may use POST.
    if request.method == "POST":
        return jsonify({
            "redirect": url_for("login")
        })

    return render_template("login.html")


@app.route("/")
@login_required
def home():
    """Display the application's home page."""
    return render_template("index.html")


@app.route("/dashboard")
@login_required
def dashboard():
    """Display database-backed articles and their reaction counts."""

    user_id = get_logged_in_user_id()

    if user_id is None:
        return render_template(
            "dashboard.html",
            username=current_user.get_id(),
            news=[],
            theme="light",
            selected_keyword="",
            selected_time_range="all",
            selected_sort_order="default",
            error_message="Your user account could not be found."
        )

    keyword = request.args.get("keyword", "").strip()
    time_range = request.args.get("time", "all")
    sort_order = request.args.get("sort", "default")
    source_value = request.args.get("source", "all")

    if time_range not in ("all", "48h", "7d"):
        time_range = "all"

    if sort_order not in ("default", "newest", "oldest"):
        sort_order = "default"

    selected_source_ids = parse_dashboard_source_ids(source_value)

    published_after = None

    if time_range == "48h":
        published_after = datetime.now(timezone.utc) - timedelta(hours=48)

    elif time_range == "7d":
        published_after = datetime.now(timezone.utc) - timedelta(days=7)

    sort_direction = "ASC" if sort_order == "oldest" else "DESC"

    user_profile = db.retrieve_user_profile_by_id(user_id) or {}
    theme = user_profile.get("theme", "light")

    try:
        news = db.get_articles_for_user(
            user_id=user_id,
            limit=100,
            published_after=published_after,
            selected_source_ids=selected_source_ids,
            keyword=keyword,
            sort_direction=sort_direction
        )

        error_message = None

    except Exception as error:
        print(f"Dashboard failed: {error}")

        news = []
        error_message = "Unable to load your news feed."

    return render_template(
        "dashboard.html",
        username=current_user.get_id(),
        news=news,
        theme=theme,
        selected_keyword=keyword,
        selected_time_range=time_range,
        selected_sort_order=sort_order,
        error_message=error_message
    )


@app.route("/sources")
@login_required
def sources():
    """Return the logged-in user's source subscriptions."""

    user_id = get_logged_in_user_id()

    if user_id is None:
        return jsonify({
            "subscribed": [],
            "available": [],
            "error": "User account could not be found."
        }), 404

    source_data = db.get_sources_for_user(user_id)

    return jsonify(source_data)


@app.post("/articles/<int:article_id>/feedback")
@login_required
def article_feedback(article_id):
    """Save or toggle article feedback for the logged-in user."""

    data = request.get_json(silent=True) or {}

    feedback_type = data.get("feedback_type")
    feedback_value = data.get("feedback_value")

    valid_feedback = {
        "reaction": {"like", "dislike"},
        "quality": {"good", "poor"}
    }

    if feedback_type not in valid_feedback:
        return jsonify({
            "success": False,
            "error": "Invalid feedback type."
        }), 400

    if feedback_value not in valid_feedback[feedback_type]:
        return jsonify({
            "success": False,
            "error": "Invalid feedback value."
        }), 400

    user_id = get_logged_in_user_id()

    if user_id is None:
        return jsonify({
            "success": False,
            "error": "User account could not be found."
        }), 404

    result = db.save_article_feedback(
        user_id=user_id,
        article_id=article_id,
        feedback_type=feedback_type,
        feedback_value=feedback_value
    )

    if not result.get("success"):
        return jsonify(result), 400

    return jsonify(result)


@app.route("/api/news/sources")
def api_news_sources():
    """Return source names used by the RSS news API."""

    return jsonify({
        "sources": [
            "all",
            *get_available_source_names()
        ]
    })


@app.route("/api/news")
def api_news():
    """Return filtered RSS news articles as JSON."""

    time_range = request.args.get("time", "all")
    sort_order = request.args.get("sort", "default")
    keyword = request.args.get("keyword", "")
    source_name = request.args.get(
        "source",
        "all"
    ).strip() or "all"

    if time_range not in filters.SUPPORTED_TIME_FILTERS:
        return jsonify({
            "error": filters.INVALID_TIME_FILTER_MESSAGE
        }), 400

    if sort_order not in filters.SUPPORTED_SORT_ORDERS:
        return jsonify({
            "error": filters.INVALID_SORT_MESSAGE
        }), 400

    available_sources = get_available_source_names()

    matching_source = next(
        (
            available_source
            for available_source in available_sources
            if source_name.casefold() == available_source.casefold()
        ),
        None
    )

    if source_name.casefold() != "all" and matching_source is None:
        return jsonify({
            "error": "Invalid source",
            "available_sources": [
                "all",
                *available_sources
            ]
        }), 400

    # Preserve the configured capitalization of the source name.
    if matching_source:
        source_name = matching_source

    articles = fetch_headlines(
        time_range=time_range,
        sort_order=sort_order,
        keyword=keyword,
        source_name=source_name
    )

    return jsonify(articles)


@app.route("/api/text", methods=["POST"])
def api_text():
    """Insert testing text into the database."""

    data = request.get_json(silent=True) or {}
    text = data.get("text")

    if not isinstance(text, str) or not text.strip():
        return jsonify({
            "error": "Text is required."
        }), 400

    return jsonify(insert_text(text))


if __name__ == "__main__":
    app.run(debug=True)