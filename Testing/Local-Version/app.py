from flask import Flask, jsonify, render_template, request
import requests 
from bs4 import BeautifulSoup
import database as db

app = Flask(__name__)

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

@app.route("/")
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