from flask import Flask, jsonify, render_template
import requests
from bs4 import BeautifulSoup

app = Flask(__name__)

# For a first demo, use RSS instead of scraping full article pages.
RSS_SOURCES = [
    {"name": "BBC", "url": "https://feeds.bbci.co.uk/news/rss.xml"},
    {"name": "NYT", "url": "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml"},
    

] 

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
            all_items.append({
                "title": title_tag.get_text(strip=True) if title_tag else "No title",
                "link": link_tag.get_text(strip=True) if link_tag else "#",
                "source": source["name"]
            })

    return all_items

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/api/news")
def api_news():
    return jsonify(fetch_headlines())

if __name__ == "__main__":
    app.run(debug=True)
