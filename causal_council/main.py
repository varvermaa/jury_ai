#!/usr/bin/env python3
"""Causal Council — three local Qwen agents debate a news article's root causes.

Examples:
    python main.py https://www.reuters.com/some/article
    python main.py --file article.txt --rounds 3 --model qwen3:8b
    python main.py --file sample_article.txt --backend mock --offline   # no Ollama needed
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from council.article import fetch_article, load_article_file
from council.dag import CausalDAG
from council.debate import Debate
from council.llm import OllamaLLM
from council.mock import MockLLM
from council.report import write_report
from council.research import Researcher


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url", nargs="?", help="URL of the news article to analyze")
    ap.add_argument("--file", help="local .txt/.html article instead of a URL")
    ap.add_argument("--rounds", type=int, default=2, help="debate rounds (default 2)")
    ap.add_argument("--model", default="qwen3:8b", help="Ollama model tag (default qwen3:8b)")
    ap.add_argument("--ollama-url", default="http://localhost:11434")
    ap.add_argument("--backend", choices=["ollama", "mock"], default="ollama")
    ap.add_argument("--offline", action="store_true", help="disable live web research")
    ap.add_argument("--max-results", type=int, default=3, help="search results per query")
    ap.add_argument("--outdir", help="output directory (default runs/<timestamp>)")
    return ap.parse_args()


def main():
    args = parse_args()
    if not args.url and not args.file:
        print("error: give an article URL or --file PATH (see --help)", file=sys.stderr)
        return 2

    article = load_article_file(args.file) if args.file else fetch_article(args.url)
    if len(article["text"]) < 200:
        print("error: could not extract meaningful article text", file=sys.stderr)
        return 1
    print(f"Article: {article['title']}  ({len(article['text'])} chars)")

    llm = MockLLM() if args.backend == "mock" else OllamaLLM(
        model=args.model, base_url=args.ollama_url)
    researcher = Researcher(max_results=args.max_results, offline=args.offline)
    dag = CausalDAG()
    debate = Debate(llm, researcher, dag, rounds=args.rounds)

    synthesis = debate.run(article)

    outdir = args.outdir or str(Path("runs") / datetime.now().strftime("%Y%m%d-%H%M%S"))
    path = write_report(outdir, article, dag, debate, synthesis, researcher)

    print(f"\nRoot causes: {', '.join(dag.root_causes()) or '(none reached consensus)'}")
    print(f"Report: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
