"""Deterministic mock LLM so the whole pipeline can be smoke-tested without Ollama.

Usage: --backend mock. It produces schema-valid turns that exercise every code
path: edge proposals, endorsements, disputes, questions (incl. research-required),
research requests, answers, and synthesis.
"""

import json
import re


class MockLLM:
    def __init__(self):
        self.turn = 0

    def chat(self, messages, temperature=None):
        last = "\n".join(m["content"] for m in messages if m["role"] == "user")
        system = messages[0]["content"]
        if "SYNTHESIS TASK" in last:
            return json.dumps({
                "root_cause_narrative": "Mock verdict: regulatory delay and cost pressure "
                                        "combined to trigger the reported event.",
                "key_root_causes": ["regulatory delay", "cost pressure"],
                "unresolved_disputes": ["whether media coverage amplified the effect"],
                "confidence": 0.6,
            })
        name = (re.search(r"You are (\w+),", system) or [None, "Agent"])[1]
        self.turn += 1
        t = self.turn

        if "PHASE 1" in last:
            return json.dumps({
                "commentary": f"{name}'s independent read (mock turn {t}).",
                "dag_ops": [
                    {"op": "add_edge", "cause": "regulatory delay", "effect": "cost pressure",
                     "confidence": 0.6, "rationale": f"{name} initial hypothesis", "sources": ["article"]},
                    {"op": "add_edge", "cause": "cost pressure", "effect": "reported event",
                     "confidence": 0.7, "rationale": "stated in the article", "sources": ["article"]},
                ],
                "answers": [], "research_requests": [],
                "questions": [{"to": {"Ada": "Bram", "Bram": "Chen", "Chen": "Ada"}.get(name, "Ada"),
                               "question": f"{name} asks: is there prior reporting on this?",
                               "requires_research": name == "Bram"}],
            })

        # Debate turns: first answer pending questions (researching when required),
        # then endorse/dispute, occasionally add a cycle-attempt edge to test rejection.
        pending = re.findall(r"^(q\d+) \(from (\w+), requires_research=(\w+)\)",
                             last, flags=re.MULTILINE)
        needs_research = any(req == "True" for _, _, req in pending)
        already_researched = "RESEARCH RESULTS" in last
        if needs_research and not already_researched:
            return json.dumps({
                "commentary": f"{name} needs outside evidence first.",
                "dag_ops": [], "answers": [], "questions": [],
                "research_requests": [{"query": "prior news coverage of this event"}],
            })
        answers = [{"question_id": qid,
                    "answer": f"{name}: yes — mock answer for {qid}.",
                    "sources": ["https://example.com/mock-article"] if already_researched else []}
                   for qid, _, _ in pending]
        return json.dumps({
            "commentary": f"{name} debates (mock turn {t}).",
            "dag_ops": [
                {"op": "endorse", "edge_id": "e1",
                 "stance": "support" if name != "Bram" else "dispute",
                 "reason": f"{name}'s stance"},
                {"op": "endorse", "edge_id": "e2", "stance": "support", "reason": "well evidenced"},
                # cycle attempt: e2's effect back to e1's cause — must be rejected
                {"op": "add_edge", "cause": "reported event", "effect": "regulatory delay",
                 "confidence": 0.4, "rationale": "cycle test", "sources": []},
            ],
            "answers": answers,
            "questions": [],
            "research_requests": [],
        })
