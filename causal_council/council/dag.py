"""Shared causal DAG the agents build together.

Edges carry a proposer, confidence, rationale, sources, and endorsements from
the other agents. Consensus = proposer plus at least one supporter, and more
support than dispute. Cycle-creating edges are rejected (it stays a DAG).
"""

import json
import re


def _norm(label: str) -> str:
    return re.sub(r"\s+", " ", label.strip()).lower()


class CausalDAG:
    def __init__(self):
        self.edges = {}   # edge_id -> dict
        self._next = 1

    # ---- structure -------------------------------------------------------

    def _would_cycle(self, cause: str, effect: str) -> bool:
        """True if effect can already reach cause."""
        adj = {}
        for e in self.edges.values():
            adj.setdefault(_norm(e["cause"]), set()).add(_norm(e["effect"]))
        target, stack, seen = _norm(cause), [_norm(effect)], set()
        while stack:
            node = stack.pop()
            if node == target:
                return True
            if node in seen:
                continue
            seen.add(node)
            stack.extend(adj.get(node, ()))
        return False

    def find_edge(self, cause: str, effect: str):
        for eid, e in self.edges.items():
            if _norm(e["cause"]) == _norm(cause) and _norm(e["effect"]) == _norm(effect):
                return eid
        return None

    def add_edge(self, cause, effect, agent, confidence=0.5, rationale="", sources=None):
        """Returns (edge_id, message). A duplicate proposal counts as support."""
        cause, effect = cause.strip(), effect.strip()
        if not cause or not effect or _norm(cause) == _norm(effect):
            return None, "rejected: empty or self-loop edge"
        existing = self.find_edge(cause, effect)
        if existing:
            self.endorse(existing, agent, "support", rationale or "independently proposed")
            return existing, f"already exists as {existing}; recorded your support"
        if self._would_cycle(cause, effect):
            return None, f"rejected: '{cause}' -> '{effect}' would create a cycle"
        eid = f"e{self._next}"
        self._next += 1
        self.edges[eid] = {
            "id": eid, "cause": cause, "effect": effect,
            "confidence": max(0.0, min(1.0, float(confidence))),
            "rationale": rationale, "proposed_by": agent,
            "sources": list(sources or []),
            "endorsements": {},  # agent -> {"stance": support|dispute, "reason": str}
        }
        return eid, f"added as {eid}"

    def endorse(self, edge_id, agent, stance, reason=""):
        e = self.edges.get(edge_id)
        if not e:
            return f"no such edge {edge_id}"
        if e["proposed_by"] == agent:
            return "you proposed this edge; your support is implicit"
        if stance not in ("support", "dispute"):
            return f"unknown stance {stance!r}"
        e["endorsements"][agent] = {"stance": stance, "reason": reason}
        return f"recorded {stance} on {edge_id}"

    # ---- queries ---------------------------------------------------------

    def _status(self, e) -> str:
        sup = sum(1 for v in e["endorsements"].values() if v["stance"] == "support")
        dis = sum(1 for v in e["endorsements"].values() if v["stance"] == "dispute")
        if sup >= 1 and sup > dis:
            return "consensus"
        if dis > sup:
            return "disputed"
        return "proposed"

    def consensus_edges(self):
        return [e for e in self.edges.values() if self._status(e) == "consensus"]

    def root_causes(self):
        """Nodes with outgoing but no incoming consensus edges."""
        edges = self.consensus_edges() or list(self.edges.values())
        causes = {_norm(e["cause"]): e["cause"] for e in edges}
        effects = {_norm(e["effect"]) for e in edges}
        return [label for key, label in causes.items() if key not in effects]

    # ---- rendering -------------------------------------------------------

    def render_text(self) -> str:
        if not self.edges:
            return "(the DAG is empty — no causal edges proposed yet)"
        lines = []
        for e in self.edges.values():
            marks = "".join(
                f" [{a}:{v['stance']}]" for a, v in e["endorsements"].items())
            lines.append(
                f'{e["id"]}: "{e["cause"]}" -> "{e["effect"]}" '
                f'(conf {e["confidence"]:.2f}, by {e["proposed_by"]}, '
                f'{self._status(e)}){marks} — {e["rationale"][:160]}')
        return "\n".join(lines)

    def to_mermaid(self) -> str:
        ids, lines = {}, ["flowchart TD"]
        def nid(label):
            key = _norm(label)
            if key not in ids:
                ids[key] = f"n{len(ids)}"
                safe = label.replace('"', "'")
                lines.append(f'    {ids[key]}["{safe}"]')
            return ids[key]
        styles = []
        for i, e in enumerate(self.edges.values()):
            a, b = nid(e["cause"]), nid(e["effect"])
            status = self._status(e)
            arrow = "-->" if status == "consensus" else "-.->"
            lines.append(f'    {a} {arrow}|{e["confidence"]:.1f}| {b}')
            if status == "disputed":
                styles.append(f"    linkStyle {i} stroke:#d33,stroke-dasharray:3")
        return "\n".join(lines + styles)

    def to_json(self) -> str:
        return json.dumps(
            {"edges": [dict(e, status=self._status(e)) for e in self.edges.values()],
             "root_causes": self.root_causes()},
            indent=2)
