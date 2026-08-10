# app.py - Main application file for the news dashboard

from datetime import timedelta

from flask import Flask, jsonify, render_template, url_for, redirect, request
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
import flask_login
import requests
from bs4 import BeautifulSoup
from google import genai
import os
from dotenv import load_dotenv
import database as db
import user_manager as manager
import bcrypt as crypto

load_dotenv()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
client = None
if GEMINI_API_KEY:
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
    except Exception as e:
        print(f"Warning: Gemini client initialization failed: {e}")
        client = None

app = Flask(__name__)
app.secret_key = "SuperSecretKey" # TODO: probably should be changed
# Login manager settings and initialization
login_manager = flask_login.LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
app.permanent_session_lifetime = timedelta(minutes=30)

# For a first demo, use RSS instead of scraping full article pages.
RSS_SOURCES = [
   # {"name": "BBC", "url": "https://feeds.bbci.co.uk/news/rss.xml"},
    #{"name": "NYT", "url": "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml"},
]

def get_article_text(url):
    response = requests.get(url, headers={"User-Agent": "TinyLocalNewsApp/1.0"}, timeout=10)
    soup = BeautifulSoup(response.text, "html.parser")
    paragraphs = soup.find_all("p")
    return " ".join(p.get_text(strip=True) for p in paragraphs)[:3000]

def summarize(article_text):
    # If no Gemini client is configured, return a friendly placeholder.
    if client is None:
        return "Summary unavailable (no Gemini API key configured)."

    try:
        response = client.models.generate_content(
            model="gemini-3.1-flash-lite",
            contents=f"Summarize in 1-2 sentences: {article_text}"
        )
        return response.text
    except Exception as e:
        print(f"Summarize failed: {e}")
        return "Summary unavailable."

def fetch_and_store_articles():
    """Fetch new articles from RSS feeds and store them in database"""
    headers = {
        "User-Agent": "TinyLocalNewsApp/1.0"
    }
    
    # Get all sources from database
    sources = db.get_all_sources()
    
    for source in sources:
        try:
            response = requests.get(source["url"], headers=headers, timeout=10)
            response.raise_for_status()
        except requests.RequestException as exc:
            print(f"Failed to fetch {source['name']}: {exc}")
            continue

        soup = BeautifulSoup(response.text, "xml")
        for item in soup.find_all("item")[:5]:  # Limit to 5 per source
            title_tag = item.find("title")
            link_tag = item.find("link")
            pub_date_tag = item.find("pubDate")
            
            if not title_tag or not link_tag:
                continue
                
            title = title_tag.get_text().strip()
            link = link_tag.get_text().strip()
            
            # Check if article already exists
            existing_article = db.get_article_by_link(link)
            if existing_article:
                continue  # Skip if already exists
                
            # Get or create source_id
            source_id = source["id"]
            
            # Generate summary using your AI function (if available)
            summary = "Summary not yet generated"  # Placeholder
            
            # Insert article
            db.insert_article(source_id, title, link, summary, pub_date_tag.get_text().strip() if pub_date_tag else None)
            
    print("Articles fetched and stored successfully")

# Also add this to ensure articles table exists:
def ensure_articles_table():
    """Ensure the articles table exists"""
    db = create_connection()
    if not db:
        return
        
    try:
        with db.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS articles (
                    id SERIAL PRIMARY KEY,
                    source_id INTEGER REFERENCES sources(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    link TEXT UNIQUE NOT NULL,
                    summary TEXT,
                    published_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            db.commit()
    except Exception as e:
        print(f"Error creating articles table: {e}")
    finally:
        if db:
            db.close()


def fetch_headlines():
    headers = {
        "User-Agent": "TinyLocalNewsApp/1.0"
    }
    all_items = []

    for source in RSS_SOURCES:
        try:
            response = requests.get(source["url"], headers=headers, timeout=10)
            response.raise_for_status()
        except requests.RequestException as exc:
            print(f"Failed: {source['url']} — {exc}")
            continue

        soup = BeautifulSoup(response.text, "xml")
        for item in soup.find_all("item")[:10]:
            title_tag = item.find("title")
            link_tag = item.find("link")
            link = link_tag.get_text(strip=True) if link_tag else "#"
            all_items.append({
                "title": title_tag.get_text(strip=True) if title_tag else "No title",
                "link": link,
                "source": source["name"],
                "summary": summarize(get_article_text(link))
            })

    return all_items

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
    email = data.get('email')
    first_name = data.get('first_name')
    last_name = data.get('last_name')

    # Validate input
    if not username or not password:
        return jsonify({'error': 'Username and password are required'}), 400

    if len(password) < 6:
        return jsonify({'error': 'Password must be at least 6 characters long'}), 400
    try:
        # Create user using your existing user manager
        new_user = manager.create_user(username, password, email, first_name, last_name)

        if new_user:
            return jsonify({'success': True})
        else:
            return jsonify({'error': 'Username already exists or registration failed'}), 400

    except Exception as e:
        print(f"Registration failed: {e}")
        return jsonify({'error': str(e)}), 400

# Dashboard route - only accessible to logged-in users
@app.route('/dashboard')
@login_required
def dashboard():
    # Get user's personalized news from stored articles
    try:
        # Get all articles from database for display
        articles = db.get_all_articles(limit=20)
        
        # Format articles for template
        formatted_articles = []
        for article in articles:
            formatted_articles.append({
                'id': article[0],
                'source_id': article[1],
                'title': article[2],
                'link': article[3],
                'summary': article[4],
                'published_at': article[5],
                'created_at': article[6],
                'source': article[7]  # source name from JOIN
            })
        
        return render_template('index.html',
                             news=formatted_articles,
                             username=current_user.username,
                             text_entries=[])
    except Exception as e:
        print(f"Error in dashboard: {e}")
        # Fallback to old behavior if database fails
        user_news = get_user_news(current_user.username)
        return render_template('index.html',
                             news=user_news,
                             username=current_user.username,
                             text_entries=[])

@app.route('/settings')
@login_required
def settings():
    profile = manager.get_user_profile(current_user.username)
    if profile is None:
        return redirect(url_for('dashboard'))
    return render_template('settings.html', profile=profile)

@app.route('/settings', methods=['POST'])
@login_required
def settings_submit():
    data = request.get_json()
    email = data.get('email')
    first_name = data.get('first_name')
    last_name = data.get('last_name')
    theme = data.get('theme', 'light')
    digest_frequency = data.get('digest_frequency', 'daily')
    notifications_enabled = bool(data.get('notifications_enabled', True))

    result = manager.update_user_settings(
        current_user.username,
        email,
        first_name,
        last_name,
        theme,
        digest_frequency,
        notifications_enabled
    )

    if result == 1:
        return jsonify({'success': True})

    return jsonify({'error': 'Failed to save settings'}), 400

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

    if data:
        return manager.user(username, True)

    return None

@app.route("/dbtest")
def dbtest():
    conn = db.create_connection()

    if conn is None:
        return "Failed to connect"

    cur = conn.cursor()
    cur.execute("SELECT version();")
    version = cur.fetchone()

    cur.close()
    conn.close()

    return f"Connected! PostgreSQL version: {version[0]}"

# Database test routes
@app.route('/dbtest/connection')
def dbtest_connection():
    """Test database connection"""
    conn = db.create_connection()
    if conn is None:
        return jsonify({'connected': False, 'error': 'Failed to connect to database'})
    
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1")
        cur.close()
        conn.close()
        return jsonify({'connected': True, 'message': 'Database connection successful'})
    except Exception as e:
        return jsonify({'connected': False, 'error': str(e)})

@app.route('/dbtest/register', methods=['POST'])
def dbtest_register():
    """Test user registration"""
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400
    
    # Hash the password
    hashed = crypto.hashpw(password.encode('utf-8'), crypto.gensalt())
    
    # Insert user
    result = db.insert_user(username, hashed)
    
    if result == 1:
        return jsonify({'success': True, 'message': 'User registered successfully'})
    else:
        return jsonify({'error': 'Failed to register user'}), 400

@app.route('/dbtest/insert', methods=['POST'])
def dbtest_insert():
    """Test text insertion"""
    data = request.get_json()
    text = data.get('text')
    
    if not text:
        return jsonify({'error': 'Text required'}), 400
    
    result = db.insert_text(text)
    
    if result == 1:
        return jsonify({'success': True, 'message': 'Text inserted successfully'})
    else:
        return jsonify({'error': 'Failed to insert text'}), 400

@app.route('/dbtest/retrieve')
def dbtest_retrieve():
    """Test data retrieval"""
    try:
        # Get user data
        users = db.retrieve_user_password('test')  # This will just check if the function works
        
        # Get text data
        texts = db.retrieve_text()
        
        return jsonify({
            'users': str(users) if users else 'No users found',
            'texts': texts,
            'message': 'Data retrieved successfully'
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 400



if __name__ == '__main__':
    app.run(debug=True)