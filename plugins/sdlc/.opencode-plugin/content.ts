// opencode plugin part of the sdlc plugin: loads the bundled agents and the ported skills,
// registers them with the host, injects SDLC_PLUGIN_ROOT into every shell command and runs
// the guard scripts before a tool executes. Dependency-free (node built-ins only) so the
// plugin loads from a local directory or a Git install without an install step.
import { readdirSync, readFileSync } from "node:fs"
import path from "node:path"
import { fileURLToPath } from "node:url"

/** The plugin's own directory (the one that holds scripts/, agents/, .opencode-plugin/). */
export const PLUGIN_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..")

/** Entry skills that are also registered as commands (sdlc-run, sdlc-init, ...). */
export const ENTRY_COMMANDS = new Set([
  "sdlc-run",
  "sdlc-init",
  "sdlc-status",
  "sdlc-help",
  "sdlc-doctor",
  "sdlc-adopt",
])

export interface AgentDef {
  id: string
  description: string
  prompt: string
}

export interface SkillDef {
  /** Skill name, also the folder name under .opencode-plugin/skills/. */
  name: string
  description: string
  path: string
  content: string
}

export interface CommandDef {
  name: string
  description: string
  template: string
}

/** Split a leading `---` frontmatter block into (lines-of-frontmatter, body). */
function splitFrontmatter(text: string): { fm: Record<string, string>; body: string } {
  const fm: Record<string, string> = {}
  if (!text.startsWith("---")) return { fm, body: text }
  const lines = text.split("\n")
  let i = 1
  for (; i < lines.length; i++) {
    if (lines[i].trim() === "---") break
    const m = lines[i].match(/^([A-Za-z][\w-]*):\s*(.*)$/)
    if (m) fm[m[1]] = m[2].trim().replace(/^["']|["']$/g, "")
  }
  return { fm, body: lines.slice(i + 1).join("\n").replace(/^\n+/, "") }
}

function readSorted(dir: string, filter: (f: string) => boolean): string[] {
  try {
    return readdirSync(dir).filter(filter).sort()
  } catch {
    return []
  }
}

/** Core agents from agents/*.md, registered as subagents named sdlc-<name>. */
export function loadAgents(): AgentDef[] {
  const dir = path.join(PLUGIN_ROOT, "agents")
  const out: AgentDef[] = []
  for (const f of readSorted(dir, (f) => f.endsWith(".md"))) {
    const { fm, body } = splitFrontmatter(readFileSync(path.join(dir, f), "utf8"))
    const name = fm.name || f.replace(/\.md$/, "")
    out.push({ id: "sdlc-" + name, description: fm.description || "", prompt: body })
  }
  return out
}

/** Ported skills from .opencode-plugin/skills/<name>/SKILL.md. */
export function loadSkills(): SkillDef[] {
  const dir = path.join(PLUGIN_ROOT, ".opencode-plugin", "skills")
  const out: SkillDef[] = []
  for (const f of readSorted(dir, (f) => !f.startsWith("."))) {
    const file = path.join(dir, f, "SKILL.md")
    let raw: string
    try {
      raw = readFileSync(file, "utf8")
    } catch {
      continue
    }
    const { fm, body } = splitFrontmatter(raw)
    out.push({ name: fm.name || f, description: fm.description || "", path: file, content: body })
  }
  return out
}

/** Commands from the ported entry skills. $ARGUMENTS in the template is filled in at execution. */
export function loadCommands(): CommandDef[] {
  return loadSkills()
    .filter((s) => ENTRY_COMMANDS.has(s.name))
    .map((s) => ({ name: s.name, description: s.description, template: s.content }))
}
