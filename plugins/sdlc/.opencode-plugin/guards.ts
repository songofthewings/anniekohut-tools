// Guard hooks for the opencode plugin. Translates an opencode tool call into the event JSON
// the bundled scripts/guard.py already understands (tool_name / tool_input / cwd, the same
// shape Claude Code feeds it) and runs it. Exit code 2 from guard.py blocks the call: the
// reason is thrown so the model sees it; any other failure never blocks (guard against
// accidents, not a security boundary). SDLC_GUARD=off in the environment switches both off.
import { spawnSync } from "node:child_process"
import path from "node:path"
import { PLUGIN_ROOT } from "./content.ts"

const MCP_WRITE_HINT = /(atlassian|confluence)/i

/** Map an opencode tool id to the Claude Code tool name guard.py expects, or null when the guards do not apply. */
export function claudeToolName(tool: string): string | null {
  const t = (tool || "").toLowerCase()
  if (t === "bash" || t === "shell") return "Bash"
  if (t === "write" || t === "edit" || t === "multiedit") return "Write"
  if (MCP_WRITE_HINT.test(tool)) {
    // opencode names MCP tools after the server and operation; guard.py wants mcp__<server>__<op>
    // with "confluence" in the name. Normalize to mcp__confluence__<op> so its heuristics apply.
    const op = tool.split(/(?:__|_)/).filter(Boolean).pop() || tool
    return "mcp__confluence__" + op
  }
  return null
}

/** Build the Claude-shaped event for guard.py, or null when the call is not guarded. */
export function claudeEvent(tool: string, input: unknown, cwd: string): Record<string, unknown> | null {
  const name = claudeToolName(tool)
  const args = (input && typeof input === "object" ? input : {}) as Record<string, unknown>
  if (name === null) return null
  if (name === "Bash") {
    const command = typeof args.command === "string" ? args.command : ""
    if (!command) return null
    return { tool_name: "Bash", tool_input: { command }, cwd }
  }
  if (name === "Write") {
    const filePath = (args.filePath ?? args.file_path ?? args.notebook_path) as string | undefined
    if (!filePath) return null
    return { tool_name: name, tool_input: { file_path: filePath }, cwd }
  }
  return { tool_name: name, tool_input: args, cwd }
}

export interface GuardResult {
  block: boolean
  reason: string
}

/** Run guard.py in the given mode ("gate" | "docs") with the event on stdin. */
export function runGuard(mode: "gate" | "docs", event: Record<string, unknown>): GuardResult {
  try {
    const r = spawnSync("python3", ["-I", path.join(PLUGIN_ROOT, "scripts", "guard.py"), mode], {
      input: JSON.stringify(event),
      timeout: 10_000,
      env: { ...process.env, SDLC_HOST: "opencode" },
    })
    if (r.error) return { block: false, reason: String(r.error) }
    const stderr = (r.stderr ?? "").toString().trim()
    if (r.status === 2) return { block: true, reason: stderr }
    return { block: false, reason: r.status !== 0 ? stderr : "" }
  } catch (err) {
    return { block: false, reason: String(err) }
  }
}

/** The guard hook body: throws to block the tool call with the reason. */
export function guardCheck(tool: string, input: unknown, cwd: string): void {
  const event = claudeEvent(tool, input, cwd)
  if (!event) return
  const mode = event.tool_name === "Bash" ? "gate" : "docs"
  const res = runGuard(mode, event)
  if (res.block) throw new Error(res.reason)
}
