#!/usr/bin/env python3
"""Report step helper (done report). Stdlib only.

  render --run RUN [--out FILE]   collect state.json, review counts and the files of the run into report.md
                                  (default <run>/report.md) and print a JSON summary with the open items.

Open items are things a person still has to do: pending or accepted review findings, tickets created from the review,
a failed or timed-out deploy, a PR comment not posted, skipped steps.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import review_report  # noqa: E402
import shiplib  # noqa: E402
import state  # noqa: E402

FILES = ["requirements.md", "challenge.md", "research.md", "plan.md", "implement.md", "verify.md", "review.md",
         "review-pr-comment.md", "autotest-guide.md"]


def collect(run):
    st = state.load(run)
    present = [f for f in FILES if os.path.isfile(os.path.join(run, f))]
    findings = None
    fpath = os.path.join(run, "review-findings.json")
    if os.path.isfile(fpath):
        with open(fpath, encoding="utf-8") as fh:
            findings = json.load(fh)
    open_items = []
    for n in state.ORDER:
        step = st["steps"].get(n)
        if step is None:
            continue
        if step["status"] == "skipped":
            open_items.append("Step %s was skipped%s" % (n, ": " + step["note"] if step.get("note") else ""))
        elif step["status"] == "failed":
            open_items.append("Step %s failed: %s" % (n, step.get("note") or "no note"))
        elif step["status"] == "pending" and state.in_range(st, n):
            open_items.append("Step %s did not run" % n)
    tally = None
    if findings:
        tally = review_report.tally(findings)
        for f in review_report.kept(findings):
            d = f.get("decision", "pending")
            if d == "pending":
                open_items.append("%s [%s] %s (%s): no decision" % (f["id"], f["severity"], f["title"], f["location"]))
            elif d == "accept" and f["severity"] in ("critical", "major"):
                open_items.append("%s [%s] %s accepted without a fix%s" % (f["id"], f["severity"], f["title"], ": " + f["note"] if f.get("note") else ""))
            elif d == "ticket":
                open_items.append("%s tracked in %s" % (f["id"], f.get("ticket") or "a ticket (key not recorded)"))
            elif d == "pr-comment" and not st.get("pr_url"):
                open_items.append("%s is in review-pr-comment.md but no PR was created: paste it into the PR yourself" % f["id"])
    return st, present, tally, open_items


def render(run):
    st, present, tally, open_items = collect(run)
    steps = st["steps"]
    lines = ["# Done report: %s %s" % (st.get("ticket") or "", st["title"]), "",
             "- Size: %s · Plan revision: %s · Verify attempts: %s" % (st.get("size") or "n/a", st["plan_revision"], st.get("verify_attempts", 0)),
             "- Branch: %s" % (st.get("branch") or "n/a"),
             "- Commits: %s" % (", ".join(c[:9] for c in st["commits"]) or "none"),
             "- Deploy run: %s" % (st.get("deploy_run_id") or "none"),
             "- Pull request: %s" % (st.get("pr_url") or "none"), "", "## Steps", "",
             "| # | Step | Status | Note |", "|---|---|---|---|"]
    for n in state.ORDER:
        if n not in steps:
            continue
        s = steps[n]
        status, note = s["status"], s.get("note", "")
        if n == "report" and status in ("pending", "running"):
            status, note = "done", "this report"  # the report is written before the step is marked done
        lines.append("| %d | %s | %s | %s |" % (state.position(n), n, status, note))
    lines += ["", "## Gates", "", "| Gate | Decision | When |", "|---|---|---|"]
    for g in sorted(st["gates"]):
        lines.append("| %s | %s | %s |" % (g, st["gates"][g].get("decision"), st["gates"][g].get("at", "")))
    if tally:
        lines += ["", "## Review", "", "Kept %d, dropped %d by the adversarial pass. Decisions: %s." % (
            tally["total"], tally["dropped"], ", ".join("%s %d" % kv for kv in sorted(tally["decision"].items())) or "none")]
    lines += ["", "## Files", ""] + ["- `%s`" % f for f in present]
    lines += ["", "## Open items", ""] + (["- " + i for i in open_items] if open_items else ["None."])
    return "\n".join(lines) + "\n", open_items


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["render"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        text, items = render(a.run)
        out = a.out or os.path.join(a.run, "report.md")
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(text)
    except (state.StateError, OSError, KeyError, ValueError) as exc:
        shiplib.emit({"error": str(exc)})
        return 1
    shiplib.emit({"written": out, "open_items": items})
    return 0


if __name__ == "__main__":
    sys.exit(main())
