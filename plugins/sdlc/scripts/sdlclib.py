"""Shared helpers for the sdlc plugin scripts. Python standard library only.

Provides:
  * a small YAML-subset reader/writer (block maps, block lists, flow lists/maps, scalars)
  * a small JSON-Schema-subset validator (type, enum, const, required, properties,
    additionalProperties, items, pattern, minimum, minItems)

Scripts are run with `python3 -I`, which does not put the script directory on
sys.path, so each script inserts its own directory before importing this module.
"""
import json
import re

SCHEMA_VERSION = 1


# --------------------------------------------------------------------------- YAML

class YamlError(ValueError):
    pass


def _strip_comment(line):
    out, quote = [], None
    for i, ch in enumerate(line):
        if quote:
            out.append(ch)
            if ch == quote and line[i - 1] != "\\":
                quote = None
        elif ch in "\"'":
            quote = ch
            out.append(ch)
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            break
        else:
            out.append(ch)
    return "".join(out).rstrip()


def _split_top(s, sep=","):
    parts, depth, quote, cur = [], 0, None, []
    for i, ch in enumerate(s):
        if quote:
            cur.append(ch)
            if ch == quote and s[i - 1] != "\\":
                quote = None
        elif ch in "\"'":
            quote = ch
            cur.append(ch)
        elif ch in "[{":
            depth += 1
            cur.append(ch)
        elif ch in "]}":
            depth -= 1
            cur.append(ch)
        elif ch == sep and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail or parts:
        parts.append(tail)
    return [p for p in parts if p != ""]


def _find_key_sep(s):
    """Index of the ':' that ends a mapping key (followed by space or EOL), outside quotes."""
    quote = None
    for i, ch in enumerate(s):
        if quote:
            if ch == quote and s[i - 1] != "\\":
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == ":" and (i + 1 == len(s) or s[i + 1] == " "):
            return i
    return -1


def _scalar(s):
    s = s.strip()
    if s == "" or s in ("null", "~", "Null", "NULL"):
        return None
    if s in ("true", "True"):
        return True
    if s in ("false", "False"):
        return False
    if s[0] == '"':
        try:
            return json.loads(s)
        except ValueError:
            raise YamlError("bad double-quoted string: %s" % s)
    if s[0] == "'":
        if s[-1] != "'" or len(s) < 2:
            raise YamlError("bad single-quoted string: %s" % s)
        return s[1:-1].replace("''", "'")
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    if s[0] in "|>&*!%@`":
        raise YamlError("unsupported YAML construct: %s" % s)
    return s


def _value(s):
    s = s.strip()
    if s.startswith("["):
        if not s.endswith("]"):
            raise YamlError("unterminated flow list: %s" % s)
        return [_value(p) for p in _split_top(s[1:-1])]
    if s.startswith("{"):
        if not s.endswith("}"):
            raise YamlError("unterminated flow map: %s" % s)
        out = {}
        for part in _split_top(s[1:-1]):
            i = _find_key_sep(part if part.endswith(":") else part)
            if i < 0:
                raise YamlError("flow map entry without ':' : %s" % part)
            out[_scalar(part[:i])] = _value(part[i + 1:])
        return out
    return _scalar(s)


def loads(text):
    lines = []
    for raw in text.splitlines():
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise YamlError("tabs are not allowed for indentation")
        stripped = _strip_comment(raw)
        if stripped.strip() == "" or stripped.strip() == "---":
            continue
        lines.append((len(stripped) - len(stripped.lstrip(" ")), stripped.strip()))
    if not lines:
        return {}
    value, i = _block(lines, 0, lines[0][0])
    if i != len(lines):
        raise YamlError("unexpected content: %s" % lines[i][1])
    return value


def _block(lines, i, indent):
    return _list(lines, i, indent) if lines[i][1].startswith("- ") or lines[i][1] == "-" else _map(lines, i, indent)


def _map(lines, i, indent):
    out = {}
    while i < len(lines) and lines[i][0] == indent and not (lines[i][1].startswith("- ") or lines[i][1] == "-"):
        text = lines[i][1]
        k = _find_key_sep(text)
        if k < 0:
            raise YamlError("expected 'key: value', got: %s" % text)
        key, rest = _scalar(text[:k]), text[k + 1:].strip()
        if key in out:
            raise YamlError("duplicate key: %s" % key)
        i += 1
        if rest:
            out[key] = _value(rest)
        elif i < len(lines) and (lines[i][0] > indent or (lines[i][0] == indent and lines[i][1].startswith("- "))):
            out[key], i = _block(lines, i, lines[i][0])
        else:
            out[key] = None
    if i < len(lines) and lines[i][0] > indent:
        raise YamlError("bad indentation near: %s" % lines[i][1])
    return out, i


def _list(lines, i, indent):
    out = []
    while i < len(lines) and lines[i][0] == indent and (lines[i][1].startswith("- ") or lines[i][1] == "-"):
        rest = lines[i][1][1:].strip()
        i += 1
        if not rest:
            if i < len(lines) and lines[i][0] > indent:
                item, i = _block(lines, i, lines[i][0])
            else:
                item = None
            out.append(item)
        elif rest[0] not in "[{\"'" and _find_key_sep(rest) >= 0:
            # "- key: value" starts an inline mapping whose further keys are indented by 2
            lines.insert(i, (indent + 2, rest))
            item, i = _map(lines, i, indent + 2)
            out.append(item)
        else:
            out.append(_value(rest))
    return out, i


_PLAIN_OK = re.compile(r"^[A-Za-z0-9_./][A-Za-z0-9_./\-]*$")
_RESERVED = ("null", "true", "false", "~", "yes", "no", "on", "off")


def _fmt_scalar(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if (not _PLAIN_OK.match(s) or s.lower() in _RESERVED or re.fullmatch(r"-?\d+(\.\d+)?", s)):
        return json.dumps(s)
    return s


def _fmt_inline(v):
    if isinstance(v, dict):
        if not v:
            return "{}"
        return "{ " + ", ".join("%s: %s" % (_fmt_scalar(k), _fmt_inline(x)) for k, x in v.items()) + " }"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_fmt_inline(x) for x in v) + "]"
    return _fmt_scalar(v)


def dumps(obj, indent=0):
    """Dump nested dicts as block maps; lists and empty dicts as flow style."""
    pad = " " * indent
    lines = []
    for k, v in obj.items():
        if isinstance(v, dict) and v:
            lines.append("%s%s:" % (pad, _fmt_scalar(k)))
            lines.append(dumps(v, indent + 2).rstrip("\n"))
        else:
            lines.append("%s%s: %s" % (pad, _fmt_scalar(k), _fmt_inline(v)))
    return "\n".join(lines) + "\n"


def load_file(path):
    with open(path, encoding="utf-8") as fh:
        return loads(fh.read())


def deep_merge(base, over):
    """Return base overlaid with over. Dicts merge recursively; everything else is replaced."""
    if not isinstance(base, dict) or not isinstance(over, dict):
        return over
    out = dict(base)
    for k, v in over.items():
        out[k] = deep_merge(base[k], v) if k in base else v
    return out


# ----------------------------------------------------------------- schema validator

_TYPES = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "null": lambda v: v is None,
}


def validate(value, schema, path="$"):
    """Return a list of 'path: message' strings. Empty list means valid."""
    errs = []
    t = schema.get("type")
    if t is not None:
        names = t if isinstance(t, list) else [t]
        if not any(_TYPES[n](value) for n in names):
            return ["%s: expected %s, got %s" % (path, "/".join(names), type(value).__name__)]
    if "const" in schema and value != schema["const"]:
        errs.append("%s: must be %r" % (path, schema["const"]))
    if "enum" in schema and value not in schema["enum"]:
        errs.append("%s: %r is not one of %s" % (path, value, schema["enum"]))
    if isinstance(value, str) and "pattern" in schema and not re.search(schema["pattern"], value):
        errs.append("%s: %r does not match %s" % (path, value, schema["pattern"]))
    if isinstance(value, (int, float)) and not isinstance(value, bool) and "minimum" in schema and value < schema["minimum"]:
        errs.append("%s: %r is below minimum %s" % (path, value, schema["minimum"]))
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for req in schema.get("required", []):
            if req not in value:
                errs.append("%s: missing required key '%s'" % (path, req))
        for k, v in value.items():
            if k in props:
                errs.extend(validate(v, props[k], "%s.%s" % (path, k)))
            elif schema.get("additionalProperties") is False:
                errs.append("%s: unknown key '%s'" % (path, k))
            elif isinstance(schema.get("additionalProperties"), dict):
                errs.extend(validate(v, schema["additionalProperties"], "%s.%s" % (path, k)))
    if isinstance(value, list):
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errs.append("%s: needs at most %d items" % (path, schema["maxItems"]))
        if schema.get("uniqueItems") and len({json.dumps(v, sort_keys=True) for v in value}) != len(value):
            errs.append("%s: items must be unique" % path)
        if "minItems" in schema and len(value) < schema["minItems"]:
            errs.append("%s: needs at least %d items" % (path, schema["minItems"]))
        if "items" in schema:
            for n, item in enumerate(value):
                errs.extend(validate(item, schema["items"], "%s[%d]" % (path, n)))
    return errs


# ------------------------------------------------------------------ hosts

HOSTS = ("claude", "codex", "opencode")
LEGACY_HOSTS = {"claude": ["claude"], "codex": ["codex"], "opencode": ["opencode"], "both": ["claude", "codex", "opencode"]}


def hosts_of(cfg):
    """The AI hosts the project uses, from `hosts`; the legacy `host` (incl. `both`) maps to a list. Default: claude."""
    cfg = cfg if isinstance(cfg, dict) else {}
    hosts = cfg.get("hosts")
    if isinstance(hosts, list) and hosts:
        return [h for h in hosts if h in HOSTS] or ["claude"]
    return list(LEGACY_HOSTS.get(cfg.get("host"), ["claude"]))


def active_host(cfg):
    """The host this process runs under: SDLC_HOST (set by the opencode plugin) when it is one of the configured hosts,
    else the first configured host."""
    hosts = hosts_of(cfg)
    env = os.environ.get("SDLC_HOST")
    return env if env in hosts else hosts[0]


# ------------------------------------------------------------------ config checks

import os  # noqa: E402


def plugin_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_schema():
    with open(os.path.join(plugin_root(), "schema", "config.schema.json"), encoding="utf-8") as fh:
        return json.load(fh)


def check_config(config, project_dir=None):
    """Validate a parsed config. Returns a list of {level, where, message}; level is error|warn."""
    out = []

    def add(level, where, msg):
        out.append({"level": level, "where": where, "message": msg})

    if not isinstance(config, dict):
        add("error", "$", "config must be a mapping")
        return out
    ver = config.get("schema")
    if isinstance(ver, int) and ver > SCHEMA_VERSION:
        add("error", "schema", "config schema %d is newer than this plugin supports (%d): update the plugin"
            % (ver, SCHEMA_VERSION))
        return out
    if isinstance(ver, int) and ver < SCHEMA_VERSION:
        add("warn", "schema", "config schema %d is older than %d: migration needed" % (ver, SCHEMA_VERSION))
    for msg in validate(config, load_schema()):
        add("error", "schema", msg)
    hosts = hosts_of(config)
    if config.get("source_host") and config["source_host"] not in hosts:
        add("error", "source_host", "source_host '%s' is not one of hosts (%s)" % (config["source_host"], ", ".join(hosts)))
    elif len(hosts) > 1 and not config.get("source_host"):
        add("warn", "source_host", "several hosts are configured but source_host is not set: the project's agents and skills "
            "cannot be kept in step across hosts (re-run /sdlc:init --section identity)")
    if "host" in config and "hosts" in config:
        add("error", "hosts", "both `host` (legacy) and `hosts` are set: remove `host`")
    elif "host" in config:
        add("warn", "host", "`host: %s` is deprecated: use `hosts: [%s]` (re-run /sdlc:init --section identity)"
            % (config["host"], ", ".join(hosts_of(config))))
    if any(f["level"] == "error" for f in out):
        return out

    t = config.get("tickets", {})
    if t.get("primary") and t["primary"] not in t.get("trackers", []):
        add("error", "tickets.primary", "primary tracker '%s' is not listed in tickets.trackers" % t["primary"])
    if t.get("trackers") and not t.get("primary"):
        add("warn", "tickets.primary", "trackers are set but 'primary' is not: new tickets have no target")
    if "jira" in t.get("trackers", []) and not (t.get("jira") or {}).get("site"):
        add("warn", "tickets.jira.site", "Jira is a tracker but no site is configured")
    if "jira" in t.get("trackers", []) and not t.get("prefixes"):
        add("warn", "tickets.prefixes", "Jira is a tracker but no ticket prefixes are configured: keys cannot be validated")
    bp = t.get("branch_pattern")
    if bp:
        for ph in re.findall(r"\{(\w+)\}", bp):
            if ph not in ("type", "key", "slug"):
                add("error", "tickets.branch_pattern", "unknown placeholder {%s} (use {type}, {key}, {slug})" % ph)

    d = config.get("deploy", {})
    if d.get("default_env") and d.get("envs") and d["default_env"] not in d["envs"]:
        add("error", "deploy.default_env", "'%s' is not in deploy.envs" % d["default_env"])
    if d.get("provider") == "github-actions" and not d.get("workflow"):
        add("error", "deploy.workflow", "provider github-actions needs a workflow file name")
    if d.get("provider") == "custom" and not (d.get("start_command") and d.get("status_command")):
        add("error", "deploy", "provider custom needs start_command and status_command")
    jp = (d.get("auto_tests") or {}).get("job_pattern")
    if jp:
        try:
            re.compile(jp)
        except re.error as exc:
            add("error", "deploy.auto_tests.job_pattern", "not a valid regular expression: %s" % exc)
    if d.get("provider") == "github-actions" and d.get("workflow") and project_dir:
        wf = os.path.join(project_dir, ".github", "workflows", d["workflow"])
        if not os.path.isfile(wf):
            add("warn", "deploy.workflow", "%s not found in .github/workflows/ on this branch (deploy cannot start until it is on the base branch)" % d["workflow"])
        else:
            import detect as _detect
            info = _detect.workflow_info(wf) or {}
            if not info.get("dispatch"):
                add("warn", "deploy.workflow", "%s has no workflow_dispatch trigger: 'gh workflow run' cannot start it" % d["workflow"])
            else:
                for key in (d.get("inputs") or {}):
                    if info.get("inputs") and key not in info["inputs"]:
                        add("warn", "deploy.inputs", "input '%s' is not declared by the workflow (it declares: %s)" % (key, ", ".join(info["inputs"])))
            if jp and info.get("jobs") and not any(re.search(jp, j) for j in info["jobs"]):
                add("warn", "deploy.auto_tests.job_pattern", "no job in %s matches '%s' (jobs: %s)" % (d["workflow"], jp, ", ".join(info["jobs"])))

    import roster as _roster
    for level, where, msg in _roster.check_hook_keys(config):
        add(level, where, msg)

    b = config.get("build", {})
    cmds = b.get("commands", {})
    if "build" in config:
        for need in ("build", "test"):
            if not cmds.get(need):
                add("error", "build.commands.%s" % need, "no '%s' command configured" % need)
        for name, cmd in cmds.items():
            if cmd and "{mvn}" in cmd:
                add("error", "build.commands.%s" % name, "unresolved {mvn} placeholder")
    else:
        add("warn", "build", "no build section: steps 5 and 6 cannot run")

    c = config.get("docs", {}).get("confluence", {})
    if c.get("enabled"):
        for need in ("site", "space", "parent_page_id"):
            if not c.get(need):
                add("error", "docs.confluence.%s" % need, "Confluence is enabled but '%s' is missing" % need)
        if c.get("write_scope", "subtree") != "subtree":
            add("warn", "docs.confluence.write_scope", "writes are not limited to the parent page subtree")

    if project_dir:
        local = config.get("docs", {}).get("local", {})
        for key in ("root", "plans", "decisions"):
            p = local.get(key)
            if p and not os.path.isdir(os.path.join(project_dir, p)):
                add("warn", "docs.local.%s" % key, "directory '%s' does not exist" % p)
        if local.get("plans") and local.get("plans_in_git") is False:
            gi = os.path.join(project_dir, ".gitignore")
            lines = open(gi, encoding="utf-8").read().split() if os.path.isfile(gi) else []
            entry = local["plans"].strip("/")
            if not any(l.strip("/") == entry for l in lines):
                add("warn", "docs.local.plans_in_git", "plans_in_git is false but '%s/' is not in .gitignore: run /sdlc:init --section docs" % entry)
        for key in ("commit_template", "pr_template"):
            p = config.get("vcs", {}).get(key)
            if p and not os.path.isfile(os.path.join(project_dir, p)):
                add("warn", "vcs.%s" % key, "file '%s' does not exist (framework default is used)" % p)
        ct = config.get("vcs", {}).get("commit_template")
        ct_path = os.path.join(project_dir, ct) if ct else None
        if ct_path and os.path.isfile(ct_path) and not config.get("tickets", {}).get("trackers"):
            with open(ct_path, encoding="utf-8") as fh:
                if "{key}" in fh.read():
                    add("warn", "vcs.commit_template",
                        "commit template uses {key} but no tracker is configured: set tickets.trackers and prefixes, or use a plain template")
        for lang, spec in config.get("review", {}).get("styleguides", {}).items():
            if spec.startswith("project:") and not os.path.isfile(os.path.join(project_dir, spec[8:])):
                add("warn", "review.styleguides.%s" % lang, "style guide file '%s' does not exist" % spec[8:])
        loc = config.get("autotests", {}).get("location", "none")
        if loc.startswith("path:") and not os.path.isdir(os.path.join(project_dir, loc[5:])):
            add("warn", "autotests.location", "path '%s' does not exist" % loc[5:])
    return out
