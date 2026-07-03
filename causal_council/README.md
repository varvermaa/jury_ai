# Causal Council

Three local **Qwen** agents (via [Ollama](https://ollama.com)) debate a news article you
pick, dig for its **root causes**, and build a shared **causal DAG** — challenging each
other with questions that force live research of *other* news articles on the web.

Standalone framework — separate from the Jury.ai extension in the repo root.

---

## The council

| Agent | Role | Bias it brings |
|---|---|---|
| **Ada** | Systems analyst | Traces structural/economic forces; asks "what upstream condition made this possible?" |
| **Bram** | Skeptic | Attacks weak causal claims, proposes confounders, demands evidence from *other* articles |
| **Chen** | Historian | Checks timelines and precedent; hunts the longer chain behind the proximate story |

Distinct personas keep the debate from collapsing into agreement.

## How a run works

1. **Independent read** — each agent reads the article alone and proposes initial
   cause→effect edges plus questions for specific other agents (no cross-contamination,
   same spirit as Jury.ai's independent panel).
2. **Debate rounds** — agents take turns: answer pending questions, endorse/dispute
   each other's edges, push the DAG upstream toward root causes, and ask new
   challenges. A question flagged `requires_research: true` forces the target agent
   to run DuckDuckGo searches, read other news articles, and cite URLs in its answer.
3. **Synthesis** — a neutral moderator call writes the verdict: root-cause narrative,
   key root causes, unresolved disputes.

The DAG is guarded by the orchestrator: duplicate edges become endorsements,
self-loops are rejected, and any edge that would create a cycle is refused —
it stays a true DAG. An edge reaches **consensus** when at least one other agent
supports it and supporters outnumber disputers. **Root causes** = consensus nodes
nothing points into.

## Install & run

```bash
cd causal_council
pip install -r requirements.txt

# needs Ollama running with a Qwen model:
ollama pull qwen3:8b

python main.py "https://example.com/some-news-article"
# or a local file:
python main.py --file sample_article.txt --rounds 3
```

Useful flags:

| Flag | Meaning |
|---|---|
| `--model qwen3:8b` | any Qwen tag Ollama has (`qwen3:14b`, `qwen2.5:7b-instruct`, …) |
| `--rounds N` | debate rounds after the independent read (default 2) |
| `--offline` | disable live web research |
| `--backend mock` | run the full pipeline with a canned LLM — no Ollama needed (smoke test) |
| `--outdir DIR` | where to write outputs (default `runs/<timestamp>/`) |

## Output

Each run writes to `runs/<timestamp>/`:

- **`report.md`** — verdict, Mermaid rendering of the DAG (solid = consensus,
  dotted = proposed/disputed), edge table, the full cross-examination Q&A with
  cited sources, every article researched mid-debate, and the commentary log
- **`dag.json`** — machine-readable DAG with endorsements and status per edge
- **`transcript.json`** — every event: proposals, endorsements, questions, answers, searches

## Smoke test (no Ollama, no network)

```bash
python main.py --file sample_article.txt --backend mock --offline
```

Exercises the entire pipeline — proposals, endorsements, disputes, a
research-required question, cycle rejection, synthesis, report generation —
with a deterministic mock model.

## Architecture

| File | Role |
|---|---|
| `main.py` | CLI entry point |
| `council/debate.py` | Orchestrator: phases, turn loop, research enforcement, applying actions |
| `council/agents.py` | The three personas + the JSON turn protocol |
| `council/dag.py` | Shared DAG: cycle rejection, endorsements, consensus, Mermaid/JSON export |
| `council/research.py` | DuckDuckGo search + page fetch → evidence notes |
| `council/llm.py` | Ollama client, `<think>` stripping, tolerant JSON extraction with retries |
| `council/article.py` | Article fetch/extraction (URL, HTML, or plain text) |
| `council/report.py` | Markdown report + JSON artifacts |
| `council/mock.py` | Deterministic mock LLM for the smoke test |
