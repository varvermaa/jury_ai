"""Write the run's outputs: markdown report (with Mermaid DAG), dag.json, transcript.json."""

import json
import os
from datetime import datetime


def write_report(outdir, article, dag, debate, synthesis, researcher):
    os.makedirs(outdir, exist_ok=True)

    with open(os.path.join(outdir, "dag.json"), "w", encoding="utf-8") as f:
        f.write(dag.to_json())
    with open(os.path.join(outdir, "transcript.json"), "w", encoding="utf-8") as f:
        json.dump({"transcript": debate.transcript, "questions": debate.questions},
                  f, indent=2, ensure_ascii=False)

    lines = [
        f"# Causal Council report — {article['title'] or 'untitled article'}",
        f"*Generated {datetime.now():%Y-%m-%d %H:%M} · source: {article['url']}*",
        "",
        "## Verdict",
        synthesis.get("root_cause_narrative", "(no narrative produced)"),
        "",
        "**Key root causes**",
    ]
    lines += [f"- {c}" for c in synthesis.get("key_root_causes", [])] or ["- (none)"]
    disputes = synthesis.get("unresolved_disputes") or []
    if disputes:
        lines += ["", "**Unresolved disputes**"] + [f"- {d}" for d in disputes]
    lines += [
        "",
        f"Moderator confidence: {synthesis.get('confidence', '?')}",
        "",
        "## Causal DAG",
        "Solid arrows = consensus edges; dotted = proposed/disputed. Labels are confidence.",
        "",
        "```mermaid",
        dag.to_mermaid(),
        "```",
        "",
        "### Edges",
        "| id | cause | effect | conf | proposer | status | endorsements |",
        "|---|---|---|---|---|---|---|",
    ]
    for e in dag.edges.values():
        marks = ", ".join(f'{a}:{v["stance"]}' for a, v in e["endorsements"].items()) or "—"
        lines.append(f'| {e["id"]} | {e["cause"]} | {e["effect"]} | {e["confidence"]:.2f} '
                     f'| {e["proposed_by"]} | {dag._status(e)} | {marks} |')

    lines += ["", "## Cross-examination"]
    answered = [q for q in debate.questions if q["answer"]]
    unanswered = [q for q in debate.questions if not q["answer"]]
    for q in answered:
        lines += [f'**{q["id"]} — {q["from"]} → {q["to"]}'
                  f'{" (research required)" if q["requires_research"] else ""}:** {q["question"]}',
                  "",
                  f'> {q["answer"]}']
        if q["sources"]:
            lines.append("> " + " · ".join(f"[source]({s})" for s in q["sources"]))
        lines.append("")
    if unanswered:
        lines += ["**Left unanswered:**"] + [
            f'- {q["id"]} {q["from"]} → {q["to"]}: {q["question"]}' for q in unanswered]

    if researcher.sources:
        lines += ["", "## Articles researched during the debate"]
        seen = set()
        for s in researcher.sources:
            if s["url"] and s["url"] not in seen:
                seen.add(s["url"])
                lines.append(f'- [{s["title"] or s["url"]}]({s["url"]}) — for query “{s["query"]}”')

    lines += ["", "## Council commentary (chronological)"]
    for ev in debate.transcript:
        if ev["kind"] == "commentary":
            lines.append(f'- **{ev["agent"]}:** {ev["content"]}')

    path = os.path.join(outdir, "report.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path
