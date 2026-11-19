@AGENTS.md

# Claude Code notes

All shared rules live in `AGENTS.md`, imported above. Edit that file, not this one, so Codex and Claude Code stay in sync.

- Read `HANDOFF.md` first if it exists, and update it before you stop (see "Start and end of every session" in `AGENTS.md`).
- The `razer-local` MCP tools (`mcp__plugin_fortnite-chroma_razer-local__*`) are read-only status and log tools, except these, which change state and need Alex's approval for each use:
  - `set_app_enabled`
  - `set_app_priority`
  - `name_custom_app`
  - `control_lighting`
  - `open_controller`
  - `preview_*`
- Commit attribution: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
