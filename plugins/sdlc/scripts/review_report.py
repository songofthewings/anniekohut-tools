#!/usr/bin/env python3
"""Findings file helpers for step 7 (review). Stdlib only. Prints JSON.

  render --findings F.json --out review.md   render review.md from a findings file
  tally  --findings F.json                    counts by severity, lens, verification and decision
  score  --findings F.json --expected E.json  recall and false-positive rate against seeded defects
  check  --findings F.json                    validate the file (exit 1 on problems)
  decide --findings F.json --id F1 --decision fix|accept|ticket|pr-comment|dismiss [--ticket KEY] [--note T]
  pr-comment --findings F.json --out FILE     write the findings decided 'pr-comment' as a PR comment body,
                                              labelled as an AI review comment (posted later by the PR step)

Findings file:
  {"scope": "...", "languages": ["python"], "tool_results": "build ok, lint 2 warnings", "summary": "...",
   "findings": [{"id": "F1", "severity": "major", "title": "...", "location": "src/a.py:12", "lens": "correctness",
                 "evidence": "...", "fix": "...", "verification": "confirmed|downgraded|dropped|unverified",
                 "decision": "fix|accept|ticket|dismiss|pending", "note": "...", "ticket": "ABC-9"}]}
Dropped findings are listed in a separate section and do not count as findings.

Expected file for score: {"defects": [{"id": "D1", "file": "src/a.py", "line": 12, "tolerance": 3}],
                          "clean": [{"file": "src/b.py", "line": 5, "tolerance": 3}]}
A finding matches a defect when file is equal and the line is within tolerance (default 3).
Any kept finding that matches no defect counts as a false positive.
"""
import argparse
import json
import re
import sys

SEVERITIES = ("critical", "major", "minor", "nit")
LENSES = ("correctness", "security", "style", "tests")
VERIFICATIONS = ("confirmed", "downgraded", "dropped", "unverified")
DECISIONS = ("fix", "accept", "pr-comment", "ticket", "dismiss", "pending")


def check(data):
    problems = []
    seen = set()
    for i, f in enumerate(data.get("findings", [])):
        tag = f.get("id") or "#%d" % (i + 1)
        if tag in seen:
            problems.append("duplicate id %s" % tag)
        seen.add(tag)
        for key, allowed in (("severity", SEVERITIES), ("lens", LENSES), ("verification", VERIFICATIONS)):
            if f.get(key) not in allowed:
                problems.append("%s: %s must be one of %s" % (tag, key, "|".join(allowed)))
        if f.get("decision", "pending") not in DECISIONS:
            problems.append("%s: decision must be one of %s" % (tag, "|".join(DECISIONS)))
        if not parse_location(f.get("location", ""))[0]:
            problems.append("%s: location must look like path:line" % tag)
        for key in ("title", "evidence", "fix"):
            if not f.get(key):
                problems.append("%s: %s is required" % (tag, key))
    return problems


def parse_location(loc):
    m = re.match(r"^(.+?):(\d+)(?:-\d+)?$", loc or "")
    return (m.group(1), int(m.group(2))) if m else (None, None)


def kept(data):
    return [f for f in data.get("findings", []) if f.get("verification") != "dropped"]


def tally(data):
    out = {"total": 0, "dropped": 0, "severity": {}, "lens": {}, "verification": {}, "decision": {}, "open": 0}
    for f in data.get("findings", []):
        out["verification"][f["verification"]] = out["verification"].get(f["verification"], 0) + 1
        if f["verification"] == "dropped":
            out["dropped"] += 1
            continue
        out["total"] += 1
        for key in ("severity", "lens"):
            out[key][f[key]] = out[key].get(f[key], 0) + 1
        d = f.get("decision", "pending")
        out["decision"][d] = out["decision"].get(d, 0) + 1
        if d == "pending":
            out["open"] += 1
    return out


def render(data):
    problems = check(data)
    if problems:
        raise ValueError("; ".join(problems))
    live = kept(data)
    live.sort(key=lambda f: (SEVERITIES.index(f["severity"]), f["id"]))
    lines = ["# Review: %s" % data.get("title", "run"), "",
             "Scope: %s · Languages: %s · Build and lint: %s" % (
                 data.get("scope", "working tree"), ", ".join(data.get("languages", [])) or "none detected",
                 data.get("tool_results", "not run")), "",
             "## Summary", "", data.get("summary", "").strip() or "No summary.", "", "## Findings", ""]
    if not live:
        lines += ["No findings.", ""]
    for f in live:
        lines += ["### %s [severity: %s] %s" % (f["id"], f["severity"], f["title"]), "",
                  "- Location: `%s`" % f["location"], "- Lens: %s" % f["lens"],
                  "- Evidence: %s" % f["evidence"], "- Suggested fix: %s" % f["fix"],
                  "- Verification: %s%s" % (f["verification"], " (" + f["verify_note"] + ")" if f.get("verify_note") else ""),
                  "- Decision: %s" % f.get("decision", "pending"), ""]
    dropped = [f for f in data.get("findings", []) if f["verification"] == "dropped"]
    if dropped:
        lines += ["## Dropped by the adversarial pass", ""]
        lines += ["- %s `%s` %s: %s" % (f["id"], f["location"], f["title"], f.get("verify_note", "no reason recorded")) for f in dropped]
        lines.append("")
    lines += ["## Decisions (G2)", "", "| Finding | Decision | Ticket / note |", "|---|---|---|"]
    for f in live:
        note = " ".join(x for x in (f.get("ticket"), f.get("note")) if x) or ""
        lines.append("| %s | %s | %s |" % (f["id"], f.get("decision", "pending"), note))
    return "\n".join(lines) + "\n"


AI_LABEL = "> 🤖 **AI review comment.** Written by an AI assistant (Claude Code, sdlc:review), not by a human reviewer. Verify before acting."


def pr_comment(data):
    items = [f for f in kept(data) if f.get("decision") == "pr-comment"]
    if not items:
        return None
    items.sort(key=lambda f: (SEVERITIES.index(f["severity"]), f["id"]))
    lines = [AI_LABEL, "", "## AI review: %d finding%s" % (len(items), "" if len(items) == 1 else "s"), ""]
    for f in items:
        lines += ["### [%s] %s" % (f["severity"], f["title"]), "", "- Location: `%s`" % f["location"],
                  "- Evidence: %s" % f["evidence"], "- Suggestion: %s" % f["fix"]]
        if f.get("note"):
            lines.append("- Note: %s" % f["note"])
        lines.append("")
    return "\n".join(lines)


def score(data, expected):
    live = kept(data)
    defects = expected.get("defects", [])
    matched, used = {}, set()
    for d in defects:
        tol = d.get("tolerance", 3)
        for f in live:
            path, line = parse_location(f["location"])
            if f["id"] in used or path != d["file"] or line is None or abs(line - d["line"]) > tol:
                continue
            matched[d["id"]] = f["id"]
            used.add(f["id"])
            break
    false_pos = [f["id"] for f in live if f["id"] not in used]
    trap_hits = []
    for t in expected.get("clean", []):
        for f in live:
            path, line = parse_location(f["location"])
            if path == t["file"] and line is not None and abs(line - t["line"]) <= t.get("tolerance", 3):
                trap_hits.append(f["id"])
    missed = [d["id"] for d in defects if d["id"] not in matched]
    n = len(defects)
    return {"defects": n, "found": len(matched), "missed": missed, "matched": matched,
            "recall": round(len(matched) / n, 3) if n else None,
            "kept_findings": len(live), "false_positives": false_pos,
            "false_positive_rate": round(len(false_pos) / len(live), 3) if live else 0.0,
            "trap_hits": sorted(set(trap_hits))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["render", "tally", "score", "check", "decide", "pr-comment"])
    ap.add_argument("--findings", required=True)
    ap.add_argument("--out")
    ap.add_argument("--expected")
    ap.add_argument("--id")
    ap.add_argument("--decision")
    ap.add_argument("--ticket")
    ap.add_argument("--note")
    a = ap.parse_args(argv)
    try:
        with open(a.findings, encoding="utf-8") as fh:
            data = json.load(fh)
        if a.command == "check":
            problems = check(data)
            out = {"ok": not problems, "problems": problems}
        elif a.command == "decide":
            if a.decision not in DECISIONS or a.decision == "pending":
                raise ValueError("--decision must be one of fix|accept|ticket|pr-comment|dismiss")
            hit = [f for f in data["findings"] if f.get("id") == a.id]
            if not hit:
                raise ValueError("no finding %s" % a.id)
            hit[0]["decision"] = a.decision
            if a.ticket:
                hit[0]["ticket"] = a.ticket
            if a.note:
                hit[0]["note"] = a.note
            with open(a.findings, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
                fh.write("\n")
            out = tally(data)
        elif a.command == "pr-comment":
            if not a.out:
                raise ValueError("--out is required")
            text = pr_comment(data)
            if text is None:
                out = {"written": None, "count": 0}
            else:
                with open(a.out, "w", encoding="utf-8") as fh:
                    fh.write(text)
                out = {"written": a.out, "count": sum(1 for f in kept(data) if f.get("decision") == "pr-comment")}
        elif a.command == "tally":
            out = tally(data)
        elif a.command == "score":
            if not a.expected:
                raise ValueError("--expected is required")
            with open(a.expected, encoding="utf-8") as fh:
                out = score(data, json.load(fh))
        else:
            if not a.out:
                raise ValueError("--out is required")
            text = render(data)
            with open(a.out, "w", encoding="utf-8") as fh:
                fh.write(text)
            out = {"written": a.out, "tally": tally(data)}
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    json.dump(out, sys.stdout, indent=2)
    print()
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
