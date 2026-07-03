"""Fetch a news article by URL, or load it from a local file, and extract clean text."""

import re
import urllib.request

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
MAX_CHARS = 8000


def _clean(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def html_to_article(html: str, url: str = "") -> dict:
    if BeautifulSoup is None:
        raise RuntimeError("beautifulsoup4 is required to parse HTML — pip install -r requirements.txt")
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]):
        tag.decompose()
    title = ""
    og = soup.find("meta", property="og:title")
    if og and og.get("content"):
        title = og["content"].strip()
    elif soup.title and soup.title.string:
        title = soup.title.string.strip()
    # Prefer <article>, fall back to all paragraphs.
    scope = soup.find("article") or soup
    paras = [p.get_text(" ", strip=True) for p in scope.find_all("p")]
    text = _clean("\n\n".join(p for p in paras if len(p) > 40))
    if len(text) < 200:  # paragraph heuristic failed; take everything
        text = _clean(scope.get_text("\n", strip=True))
    return {"title": title, "text": text[:MAX_CHARS], "url": url}


def fetch_article(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        html = resp.read().decode("utf-8", errors="replace")
    return html_to_article(html, url)


def load_article_file(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    if path.endswith((".html", ".htm")):
        return html_to_article(raw, url=path)
    lines = raw.strip().splitlines()
    title = lines[0].strip() if lines else path
    return {"title": title, "text": _clean(raw)[:MAX_CHARS], "url": path}
