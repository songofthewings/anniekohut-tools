#!/usr/bin/env python3
"""Read values from .sdlc/config.yaml (overlaid with config.local.yaml). Prints JSON.

Usage: python3 -I cfg.py [--project DIR] get KEY [KEY ...]   (dotted keys, e.g. docs.local.plans)
       python3 -I cfg.py [--project DIR] dump
Exit codes: 0 ok, 1 config missing or unreadable. Missing keys print null.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlclib  # noqa: E402


def load_config(project):
    base = os.path.join(project, ".sdlc", "config.yaml")
    if not os.path.isfile(base):
        raise FileNotFoundError("no .sdlc/config.yaml in %s: run /sdlc:init" % project)
    cfg = sdlclib.load_file(base)
    local = os.path.join(project, ".sdlc", "config.local.yaml")
    if os.path.isfile(local):
        cfg = sdlclib.deep_merge(cfg, sdlclib.load_file(local) or {})
    return cfg


def get(cfg, dotted):
    cur = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", default=".")
    ap.add_argument("command", choices=["get", "dump"])
    ap.add_argument("keys", nargs="*")
    a = ap.parse_args(argv)
    try:
        cfg = load_config(os.path.abspath(a.project))
    except (OSError, sdlclib.YamlError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    out = cfg if a.command == "dump" else {k: get(cfg, k) for k in a.keys}
    json.dump(out, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
