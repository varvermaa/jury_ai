"""Live web research: DuckDuckGo search + page fetch, returned as evidence notes.

Agents can't just assert things — when challenged, they issue research_requests
and the orchestrator runs them through here, feeding real articles back in.
"""

import urllib.request

from .article import UA, html_to_article

try:  # the package was renamed duckduckgo_search -> ddgs
    from ddgs import DDGS
except ImportError:
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        DDGS = None

SNIPPET_CHARS = 1800


class Researcher:
    def __init__(self, max_results=3, fetch_pages=True, offline=False):
        self.max_results = max_results
        self.fetch_pages = fetch_pages
        self.offline = offline
        self.sources = []  # every article touched during the debate, for the report

    def search(self, query: str) -> list:
        """Return evidence notes: [{query, title, url, content}]."""
        if self.offline:
            return []
        if DDGS is None:
            raise RuntimeError("ddgs package not installed — pip install -r requirements.txt")
        try:
            with DDGS() as ddg:
                hits = list(ddg.text(query, max_results=self.max_results))
        except Exception as e:
            return [{"query": query, "title": "(search failed)", "url": "",
                     "content": f"search error: {e}"}]
        notes = []
        for hit in hits:
            url = hit.get("href") or hit.get("url") or ""
            note = {
                "query": query,
                "title": hit.get("title", ""),
                "url": url,
                "content": hit.get("body", ""),
            }
            if self.fetch_pages and url:
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": UA})
                    with urllib.request.urlopen(req, timeout=20) as resp:
                        html = resp.read(1_000_000).decode("utf-8", errors="replace")
                    text = html_to_article(html, url)["text"]
                    if len(text) > len(note["content"]):
                        note["content"] = text[:SNIPPET_CHARS]
                except Exception:
                    pass  # keep the search snippet
            notes.append(note)
            self.sources.append({"title": note["title"], "url": url, "query": query})
        return notes
