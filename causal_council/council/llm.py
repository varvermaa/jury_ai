"""LLM backends (Ollama for Qwen, Mock for dry runs) + robust JSON extraction."""

import json
import re
import urllib.request


THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)


def strip_think(text: str) -> str:
    """Qwen3 emits <think>...</think> reasoning blocks; drop them."""
    return THINK_RE.sub("", text).strip()


class OllamaLLM:
    """Minimal client for Ollama's /api/chat (non-streaming)."""

    def __init__(self, model="qwen3:8b", base_url="http://localhost:11434",
                 temperature=0.7, num_ctx=16384, timeout=300):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.num_ctx = num_ctx
        self.timeout = timeout

    def chat(self, messages, temperature=None) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": self.temperature if temperature is None else temperature,
                "num_ctx": self.num_ctx,
            },
        }
        req = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            body = json.loads(resp.read())
        return strip_think(body["message"]["content"])


def extract_json(text: str):
    """Pull the first JSON object out of model output.

    Tries a fenced ```json block first, then a balanced-brace scan.
    Raises ValueError if nothing parses.
    """
    text = strip_think(text)
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidates = []
    if fence:
        candidates.append(fence.group(1))
    start = text.find("{")
    if start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[start:i + 1])
                    break
    for cand in candidates:
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            continue
    raise ValueError(f"no parseable JSON object in model output: {text[:200]!r}")


def json_call(llm, messages, retries=2):
    """Chat call that must yield a JSON object; on parse failure, re-ask with the error."""
    convo = list(messages)
    last_err = None
    for _ in range(retries + 1):
        raw = llm.chat(convo)
        try:
            return extract_json(raw)
        except ValueError as e:
            last_err = e
            convo = convo + [
                {"role": "assistant", "content": raw},
                {"role": "user", "content":
                    "Your reply was not valid JSON. Reply again with ONLY one JSON "
                    "object matching the required schema — no prose, no markdown."},
            ]
    raise RuntimeError(f"model failed to produce valid JSON after retries: {last_err}")
