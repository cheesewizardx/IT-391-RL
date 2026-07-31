# app.py - Main application file for the news dashboard

from datetime import timedelta
from flask import Flask, jsonify, render_template, url_for, redirect, request
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
import flask_login
import os
from dotenv import load_dotenv
import database as db
from services import article_filter_service
from services import article_service
from services import rss_service
import user_manager as manager
import requests
from bs4 import BeautifulSoup


load_dotenv()

app = Flask(__name__)
app.secret_key = "SuperSecretKeyv15" # TODO: probably should be changed
# Login manager settings and initialization
login_manager = flask_login.LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
app.permanent_session_lifetime = timedelta(minutes=30)

# Import services
from services.ai_service import ai_service
from services.rss_service import store_articles_for_source, summarize_pending_articles
from services.article_service import get_dashboard_articles 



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
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'A JSON request body is required'}), 400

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

    # bcrypt only accepts the first 72 bytes of a password safely.
    if len(password.encode('utf-8')) > 72:
        return jsonify({'error': 'Password must be 72 bytes or fewer'}), 400
    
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

# Login route
@login_manager.user_loader
def load_user(user_id):
    print(f"DEBUG Flask Login loading user_id={user_id} type={type(user_id)}")
    return manager.get_user_by_id(int(user_id))

@app.route('/login', methods=['GET'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('login.html')

# Handle login form submission
@app.route('/login', methods=['POST'])
def handle_login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'A JSON request body is required'}), 400

    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({'error': 'Username and password are required'}), 400
    try:
        user = manager.verify_user(username, password)
        if user:
            login_user(user, remember=False)
            return jsonify({'success': True})
        else:
            return jsonify({'error': 'Invalid username or password'}), 401
    except Exception as e:
        print(f"Login failed: {e}")
        return jsonify({'error': str(e)}), 400

# Dashboard route - only accessible to logged-in users
@app.route('/dashboard')
@login_required
def dashboard():
    articles = []
    error_message = None
    time_range = request.args.get('time', 'all')
    source_filter = request.args.get('source', 'all')
    keyword = request.args.get('keyword', '')
    sort_order = request.args.get('sort', 'default')
    selected_source_ids = None

    try:
        selected_source_ids = article_filter_service.parse_source_ids(source_filter)
        articles = article_service.get_dashboard_articles(
            user_id=current_user.id,
            time_range=time_range,
            selected_source_ids=selected_source_ids,
            keyword=keyword,
            sort_order=sort_order
        )

        if not articles:
            error_message = "No personalized articles available yet."

    except (TypeError, ValueError) as e:
        print(f"Invalid dashboard filter: {e}")
        error_message = str(e)
    except Exception as e:
        print(f"Error loading dashboard articles: {e}")
        error_message = "Unable to load your personalized news right now."

    profile = manager.get_user_profile(current_user.username) or {}

    return render_template(
        'dashboard.html',
        news=articles,
        username=current_user.username,
        theme=profile.get('theme', 'light'),
        error_message=error_message,
        selected_time_range=time_range,
        selected_source_filter=source_filter,
        selected_source_ids=selected_source_ids or [],
        selected_keyword=keyword,
        selected_sort_order=sort_order
    )

# Settings route - only accessible to logged-in users
@app.route('/settings')
@login_required
def settings():
    profile = manager.get_user_profile(current_user.username) or {
        'email': '',
        'first_name': '',
        'last_name': '',
        'theme': 'light',
        'digest_hours': 48,
        'notifications_enabled': True
    }

    return render_template(
        'settings.html',
        username=current_user.username,
        profile=profile,
        saved=request.args.get('saved') == '1'
    )

# Handle settings form submission
@app.route('/settings', methods=['POST'])
@login_required
def update_settings():
    email = request.form.get('email', '').strip() or None
    first_name = request.form.get('first_name', '').strip() or None
    last_name = request.form.get('last_name', '').strip() or None
    theme = request.form.get('theme', 'light')
    notifications_enabled = request.form.get('notifications_enabled') == 'on'

    try:
        digest_hours = int(request.form.get('digest_hours', '48'))
    except ValueError:
        digest_hours = 0

    profile = {
        'email': email,
        'first_name': first_name,
        'last_name': last_name,
        'theme': theme,
        'digest_hours': digest_hours,
        'notifications_enabled': notifications_enabled
    }

    if theme not in ('light', 'dark') or digest_hours not in (24, 48, 168):
        return render_template(
            'settings.html',
            username=current_user.username,
            profile=profile,
            error='Invalid settings selection.',
            saved=False
        ), 400

    try:
        success = manager.update_user_settings(
            current_user.username,
            email,
            first_name,
            last_name,
            theme,
            digest_hours,
            notifications_enabled
        )

        if success:
            return redirect(url_for('settings', saved='1'))

        return render_template(
            'settings.html',
            username=current_user.username,
            profile=profile,
            error='Failed to update settings.',
            saved=False
        ), 400
    except Exception as e:
        print(f"Error updating settings: {e}")
        return render_template(
            'settings.html',
            username=current_user.username,
            profile=profile,
            error='An error occurred while updating settings.',
            saved=False
        ), 500

# Sources route - only accessible to logged-in users
@app.route('/sources', methods=['GET'])
@login_required
def get_sources():
    try:
        data = db.get_sources_for_user(current_user.id)

        return jsonify(data)

    except Exception as e:
        print(f"Error loading sources: {e}")
        return jsonify({
            "error": "Unable to load sources"
        }), 500

#user toggles a subscription to a source on or off
@app.route('/sources/<int:source_id>/toggle', methods=['POST'])
@login_required
def toggle_source(source_id):
    try:
        result = db.toggle_user_source_subscription(
            current_user.id,
            source_id
        )

        if result.get("success"):
            return jsonify(result)

        return jsonify({
            "error": "Unable to update subscription"
        }), 400

    except Exception as e:
        print(f"Error toggling source: {e}")
        return jsonify({
            "error": "Server error"
        }), 500

# Handle saving text entries (from dashboard)
@app.route('/save_text_entry', methods=['POST'])
@login_required
def save_text_entry():
    try:
        content = request.form.get('content')
        
        if not content:
            return jsonify({'error': 'Content is required'}), 400
        
        # Save to database - need to implement this in database.py
        success = db.insert_user_text_entry(current_user.id, content)
        
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'error': 'Failed to save text entry'}), 400
    except Exception as e:
        print(f"Error saving text entry: {e}")
        return jsonify({'error': 'An error occurred while saving text entry'}), 500
# Logout route
@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

#hidden flask ai summary route
@app.route('/tasks/summarize', methods=['POST'])
def summarize_task():
    count = rss_service.summarize_pending_articles()
    return jsonify({
        "summarized": count
    })

# Feedback route
@app.route(
    "/articles/<int:article_id>/feedback",
    methods=["POST"]
)
@login_required
def save_article_feedback(article_id):
    data = request.get_json(silent=True) or {}

    quality_rating = data.get("quality_rating")
    reaction = data.get("reaction")

    if quality_rating not in (
        None,
        "gold",
        "trash"
    ):
        return jsonify({
            "error": "Invalid quality rating"
        }), 400

    if reaction not in (
        None,
        "up",
        "down"
    ):
        return jsonify({
            "error": "Invalid reaction"
        }), 400

    success = db.save_article_feedback(
        current_user.id,
        article_id,
        quality_rating=quality_rating,
        reaction=reaction
    )

    if not success:
        return jsonify({
            "error": "Unable to save feedback"
        }), 500

    return jsonify({
        "success": True
    })

if __name__ == '__main__':
    app.run(debug=True)