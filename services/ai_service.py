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


class SummarizationError(Exception):
    """The Gemini call itself failed (rate limit, outage, empty response).

    Transient: callers should leave the article pending for a retry rather
    than permanently marking it "Summary Unavailable".
    """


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
        except Exception as e:
            # Raising (rather than returning a canned string) keeps a
            # transient failure like a 429 from being written to the DB as
            # the article's permanent summary.
            raise SummarizationError(f"Gemini call failed: {e}") from e

        if not response.text or not response.text.strip():
            # Can happen when the model blocks the content - treat like any
            # other API-side failure so a NULL/blank never gets stored.
            raise SummarizationError("Gemini returned an empty response")

        return response.text

    def summarize_url(self, url, fallback_text=None):
        fetch_error = None

        try:
            text = self.get_article_text(url)
        except Exception as e:
            print(f"Article fetch failed ({e})")
            fetch_error = e
            text = ""

        # A successful fetch can still return no usable text (video-only pages,
        # paywalls, pages with no <p> content) - treat that the same as a
        # failed fetch and fall back rather than sending blank text to Gemini.
        if not text or not text.strip():
            if not fallback_text or not fallback_text.strip():
                reason = f"fetch failed: {fetch_error}" if fetch_error else "fetched page had no usable text"
                raise ValueError(f"No article text or fallback description available to summarize ({reason})")
            print("No usable article text, falling back to RSS description")
            text = fallback_text

        return self.summarize(text)


ai_service = AIService()

