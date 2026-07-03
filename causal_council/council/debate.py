"""Orchestrator: runs the three-phase debate and applies agent actions to the DAG.

Phase 1  independent read  — each agent forms hypotheses without seeing the others
Phase 2  debate rounds     — turns with cross-questioning; research-backed answers
Phase 3  synthesis         — a moderator call writes the root-cause verdict
"""

from .agents import PERSONAS, system_prompt
from .llm import json_call

MAX_RESEARCH_PER_TURN = 3
TRANSCRIPT_WINDOW = 12


class Debate:
    def __init__(self, llm, researcher, dag, rounds=2, personas=None, log=print):
        self.llm = llm
        self.researcher = researcher
        self.dag = dag
        self.rounds = rounds
        self.personas = personas or PERSONAS
        self.names = [p["name"] for p in self.personas]
        self.log = log
        self.transcript = []   # chronological events
        self.questions = []    # {"id","from","to","question","requires_research","answer","sources"}
        self._qnext = 1

    # ---- context building --------------------------------------------------

    def _article_block(self, article):
        return (f"THE ARTICLE UNDER ANALYSIS\nTitle: {article['title']}\n"
                f"Source: {article['url']}\n\n{article['text']}")

    def _pending_for(self, name):
        return [q for q in self.questions if q["to"] == name and q["answer"] is None]

    def _recent_commentary(self, exclude):
        lines = []
        for ev in self.transcript[-TRANSCRIPT_WINDOW:]:
            if ev["kind"] == "commentary" and ev["agent"] != exclude:
                lines.append(f'{ev["agent"]}: {ev["content"]}')
            elif ev["kind"] == "answer" and ev["agent"] != exclude:
                lines.append(f'{ev["agent"]} answered {ev["question_id"]}: {ev["content"][:200]}')
        return "\n".join(lines) or "(nothing yet)"

    def _turn_prompt(self, article, name, phase):
        parts = [self._article_block(article)]
        if phase == "independent":
            parts.append(
                "PHASE 1 — INDEPENDENT READ. You have not heard the others. Propose "
                "your initial causal edges (3-6), and 1-2 questions for specific "
                "other council members. Do not endorse (there is nothing to endorse yet).")
        else:
            parts.append(f"CURRENT SHARED DAG\n{self.dag.render_text()}")
            parts.append(f"RECENT COUNCIL DISCUSSION\n{self._recent_commentary(name)}")
            pend = self._pending_for(name)
            if pend:
                qtext = "\n".join(
                    f'{q["id"]} (from {q["from"]}, requires_research={q["requires_research"]}): {q["question"]}'
                    for q in pend)
                parts.append(f"QUESTIONS AWAITING YOUR ANSWER\n{qtext}")
            parts.append(
                "PHASE 2 — DEBATE. Answer your pending questions (research first if "
                "required), endorse or dispute the others' edges, refine the DAG "
                "toward true ROOT causes (push upstream), and challenge weak claims "
                "with new questions.")
        return "\n\n".join(parts)

    # ---- running -------------------------------------------------------------

    def run(self, article):
        self.log(f"── Phase 1: independent read ({', '.join(self.names)})")
        pending_actions = []
        for p in self.personas:
            actions = self._call_agent(p, self._turn_prompt(article, p["name"], "independent"))
            pending_actions.append((p["name"], actions))
        for name, actions in pending_actions:  # apply after all have read, so phase 1 stays independent
            self._apply(name, actions)

        for r in range(1, self.rounds + 1):
            self.log(f"── Phase 2: debate round {r}/{self.rounds}")
            for p in self.personas:
                actions = self._agent_turn_with_research(p, article)
                self._apply(p["name"], actions)

        self.log("── Phase 3: synthesis")
        return self._synthesize(article)

    def _call_agent(self, persona, user_msg, extra_msgs=()):
        messages = [{"role": "system", "content": system_prompt(persona, self.names)},
                    {"role": "user", "content": user_msg}, *extra_msgs]
        return json_call(self.llm, messages)

    def _agent_turn_with_research(self, persona, article):
        name = persona["name"]
        user_msg = self._turn_prompt(article, name, "debate")
        actions = self._call_agent(persona, user_msg)

        must_research = any(q["requires_research"] for q in self._pending_for(name))
        requests = (actions.get("research_requests") or [])[:MAX_RESEARCH_PER_TURN]
        if not requests and must_research:
            requests = []  # give the model one nudge to comply below
        if not requests and not must_research:
            return actions

        evidence, nudge = [], ""
        for req in requests:
            query = (req or {}).get("query", "").strip()
            if not query:
                continue
            self.log(f"   {name} researches: {query!r}")
            notes = self.researcher.search(query)
            self.transcript.append({"kind": "research", "agent": name, "query": query,
                                    "results": [{"title": n["title"], "url": n["url"]} for n in notes]})
            evidence.extend(notes)
        if must_research and not evidence:
            nudge = ("\nREMINDER: a question addressed to you has requires_research=true. "
                     "You skipped research; base your answer on the article only and say "
                     "so explicitly, or lower your confidence accordingly.")

        if evidence:
            ev_text = "\n\n".join(
                f'[{n["url"] or "no-url"}] {n["title"]}\n{n["content"][:1500]}' for n in evidence)
        else:
            ev_text = "(no research results available)"
        followup = (f"RESEARCH RESULTS\n{ev_text}\n{nudge}\n\n"
                    "Now give your FINAL turn as one JSON object (same schema). Cite the "
                    "URLs above in 'sources' where they back your answers or edges. "
                    "research_requests must be empty this time.")
        import json as _json
        return self._call_agent(persona, user_msg, extra_msgs=[
            {"role": "assistant", "content": _json.dumps(actions)},
            {"role": "user", "content": followup},
        ])

    # ---- applying actions ------------------------------------------------------

    def _apply(self, name, actions):
        commentary = (actions.get("commentary") or "").strip()
        if commentary:
            self.transcript.append({"kind": "commentary", "agent": name, "content": commentary})
            self.log(f"   {name}: {commentary}")
        for op in actions.get("dag_ops") or []:
            kind = (op or {}).get("op")
            if kind == "add_edge":
                eid, msg = self.dag.add_edge(
                    op.get("cause", ""), op.get("effect", ""), name,
                    op.get("confidence", 0.5), op.get("rationale", ""), op.get("sources"))
                self.transcript.append({"kind": "dag_op", "agent": name, "op": op, "result": msg})
                self.log(f'   {name} edge: {op.get("cause","?")} -> {op.get("effect","?")} ({msg})')
            elif kind == "endorse":
                msg = self.dag.endorse(op.get("edge_id", ""), name,
                                       op.get("stance", ""), op.get("reason", ""))
                self.transcript.append({"kind": "dag_op", "agent": name, "op": op, "result": msg})
        for ans in actions.get("answers") or []:
            qid = (ans or {}).get("question_id")
            q = next((q for q in self.questions if q["id"] == qid and q["to"] == name), None)
            if q:
                q["answer"] = ans.get("answer", "")
                q["sources"] = ans.get("sources") or []
                self.transcript.append({"kind": "answer", "agent": name, "question_id": qid,
                                        "content": q["answer"], "sources": q["sources"]})
        for question in actions.get("questions") or []:
            to = (question or {}).get("to", "")
            if to == name or to not in self.names:
                continue
            q = {"id": f"q{self._qnext}", "from": name, "to": to,
                 "question": question.get("question", ""),
                 "requires_research": bool(question.get("requires_research")),
                 "answer": None, "sources": []}
            self._qnext += 1
            self.questions.append(q)
            self.transcript.append({"kind": "question", "agent": name, **q})
            self.log(f'   {name} asks {to}: {q["question"][:100]}')

    # ---- synthesis ---------------------------------------------------------------

    def _synthesize(self, article):
        prompt = (
            f"{self._article_block(article)}\n\n"
            f"FINAL SHARED DAG\n{self.dag.render_text()}\n\n"
            f"ROOT-CAUSE CANDIDATES (no incoming consensus edges): "
            f"{', '.join(self.dag.root_causes()) or '(none)'}\n\n"
            "SYNTHESIS TASK: You are now the neutral moderator. Write the council's "
            "verdict as ONLY one JSON object:\n"
            '{"root_cause_narrative": "2-3 paragraphs tracing the causal chain from '
            'root causes to the event", "key_root_causes": ["..."], '
            '"unresolved_disputes": ["..."], "confidence": 0.0-1.0}')
        messages = [{"role": "system",
                     "content": "You are a rigorous, neutral moderator summarizing a causal analysis."},
                    {"role": "user", "content": prompt}]
        return json_call(self.llm, messages)
