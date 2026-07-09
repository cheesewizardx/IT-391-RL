from flask import Flask, jsonify, render_template
import requests
from bs4 import BeautifulSoup
from google import genai
import os
from dotenv import load_dotenv

load_dotenv()
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

app = Flask(__name__)

# For a first demo, use RSS instead of scraping full article pages.
RSS_SOURCES = [
    {"name": "BBC", "url": "https://feeds.bbci.co.uk/news/rss.xml"},
    #{"name": "NYT", "url": "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml"},
    

] 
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
            link= link_tag.get_text(strip=True) if link_tag else "#"
            all_items.append({
                "title": title_tag.get_text(strip=True) if title_tag else "No title",
                "link":link,
                "source": source["name"],
                "summary": summarize(get_article_text(link))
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
