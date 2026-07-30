import os

from dotenv import load_dotenv
from google import genai
import requests
from bs4 import BeautifulSoup

load_dotenv()

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


class AIService:
    def __init__(self):
        self.client = None

        api_key = os.environ.get("GEMINI_API_KEY", "")

        if api_key:
            try:
                self.client = genai.Client(api_key=api_key)
            except Exception as e:
                print(f"Gemini initialization failed: {e}")

    def available(self):
        return self.client is not None

    def get_article_text(self, url):
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=10
        )

        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        paragraphs = soup.find_all("p")

        return " ".join(
            p.get_text(strip=True)
            for p in paragraphs
        )[:3000]

    def summarize(self, article_text):
        if not self.available():
            return "Summary unavailable (no Gemini API key configured)."

        try:
            response = self.client.models.generate_content(
                model="gemini-3.1-flash-lite",
                contents=f"Summarize in 1-2 sentences:\n\n{article_text}"
            )

            return response.text

        except Exception as e:
            print(f"Summarization failed: {e}")
            return "Summary unavailable."

    def summarize_url(self, url, fallback_text=None):
        try:
            text = self.get_article_text(url)
        except Exception as e:
            if not fallback_text:
                raise
            print(f"Article fetch failed ({e}), falling back to RSS description")
            text = fallback_text

        return self.summarize(text)


ai_service = AIService()

