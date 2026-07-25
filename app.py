# app.py - Main application file for the news dashboard

from datetime import timedelta
from flask import Flask, jsonify, render_template, url_for, redirect, request
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
import flask_login
import os
from dotenv import load_dotenv
import database as db
from services import article_service
import user_manager as manager
import requests
from bs4 import BeautifulSoup


load_dotenv()

app = Flask(__name__)
app.secret_key = "SuperSecretKey" # TODO: probably should be changed
# Login manager settings and initialization
login_manager = flask_login.LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
app.permanent_session_lifetime = timedelta(minutes=30)

# Import services
from services.ai_service import ai_service
from services.rss_service import store_articles, fetch_all_sources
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

# Login route
@app.route('/login', methods=['GET'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('login.html')

# Handle login form submission
@app.route('/login', methods=['POST'])
def handle_login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({'error': 'Username and password are required'}), 400
    try:
        user = manager.authenticate_user(username, password)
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
    # Get user's personalized news from stored articles in the database
    try:
        # Get all articles from database for display
        articles = article_service.get_dashboard_articles(
           user_id=current_user.id
        )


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
        # Fallback to RSS feed if database fails
        user_news = get_user_news(current_user.username)
        return render_template('index.html',
                             news=user_news,
                             username=current_user.username,
                             text_entries=[])

# Settings route - only accessible to logged-in users
@app.route('/settings')
@login_required
def settings():
    # Get user's profile data
    profile = manager.get_user_profile(current_user.username)
    
    return render_template('settings.html', 
                         username=current_user.username,
                         profile=profile)

# Handle settings form submission
@app.route('/settings', methods=['POST'])
@login_required
def update_settings():
    try:
        # Get form data
        email = request.form.get('email')
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        theme = request.form.get('theme')
        digest_frequency = request.form.get('digest_frequency')
        notifications_enabled = request.form.get('notifications_enabled') == 'on'
        
        # Update user settings
        success = manager.update_user_settings(
            current_user.username,
            email,
            first_name,
            last_name,
            theme,
            digest_frequency,
            notifications_enabled
        )
        
        if success:
            return redirect(url_for('settings'))
        else:
            return render_template('settings.html', 
                                 username=current_user.username,
                                 error='Failed to update settings')
    except Exception as e:
        print(f"Error updating settings: {e}")
        return render_template('settings.html', 
                             username=current_user.username,
                             error='An error occurred while updating settings')

# Sources route - only accessible to logged-in users
@app.route('/sources')
@login_required
def sources():
    # Get all sources from database
    sources = db.get_all_sources()
    
    return render_template('sources.html', 
                         username=current_user.username,
                         sources=sources)

# Handle adding a new source
@app.route('/sources', methods=['POST'])
@login_required
def add_source():
    try:
        name = request.form.get('name')
        url = request.form.get('url')
        
        if not name or not url:
            return render_template('sources.html', 
                                 username=current_user.username,
                                 error='Name and URL are required')
        
        # Add source to database
        success = db.insert_source(name, url)
        
        if success:
            return redirect(url_for('sources'))
        else:
            return render_template('sources.html', 
                                 username=current_user.username,
                                 error='Failed to add source')
    except Exception as e:
        print(f"Error adding source: {e}")
        return render_template('sources.html', 
                             username=current_user.username,
                             error='An error occurred while adding source')

# Handle deleting a source
@app.route('/sources/<int:source_id>', methods=['DELETE'])
@login_required
def delete_source(source_id):
    try:
        # Delete source from database
        success = db.delete_source(source_id)
        
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'error': 'Failed to delete source'}), 400
    except Exception as e:
        print(f"Error deleting source: {e}")
        return jsonify({'error': 'An error occurred while deleting source'}), 500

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

if __name__ == '__main__':
    app.run(debug=True)