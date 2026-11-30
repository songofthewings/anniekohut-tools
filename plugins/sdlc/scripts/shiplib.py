"""Shared helpers for the ship scripts (commit, deploy, pr, report). Stdlib only.

Every action that changes something outside the working tree goes through run_cmd(), which in dry-run mode
only reports the command. gate_ok() is the hard guard: an outward action refuses to run unless the matching
gate is recorded in the run's state.json.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import state  # noqa: E402


class ShipError(Exception):
    pass


def run_cmd(argv, dry_run=False, cwd=None, shell=False, timeout=300):
    """Run a command. Returns {cmd, dry_run, rc, out, err}. Never raises on a non-zero exit."""
    shown = argv if isinstance(argv, str) else " ".join(_q(a) for a in argv)
    if dry_run:
        return {"cmd": shown, "dry_run": True, "rc": 0, "out": "", "err": ""}
    try:
        r = subprocess.run(argv, cwd=cwd, shell=shell, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as exc:
        return {"cmd": shown, "dry_run": False, "rc": 127, "out": "", "err": str(exc)}
    except subprocess.TimeoutExpired:
        return {"cmd": shown, "dry_run": False, "rc": 124, "out": "", "err": "timed out after %ds" % timeout}
    return {"cmd": shown, "dry_run": False, "rc": r.returncode, "out": r.stdout, "err": r.stderr}


def _q(a):
    return a if a and all(c.isalnum() or c in "-_./=:@%+," for c in a) else "'" + a.replace("'", "'\\''") + "'"


def gate_ok(run, gate, allowed):
    """Raise ShipError unless the latest decision of `gate` in the run is one of `allowed`."""
    if not run:
        raise ShipError("--run is required: %s must be recorded before this action" % gate)
    try:
        st = state.load(run)
    except (state.StateError, OSError) as exc:
        raise ShipError(str(exc))
    got = st["gates"].get(gate, {}).get("decision")
    if got not in allowed:
        raise ShipError("gate %s is %s; needs %s before this action" % (gate, got or "not recorded", "/".join(sorted(allowed))))
    return st


def emit(obj):
    json.dump(obj, sys.stdout, indent=2)
    print()
