# Claude Code Hooks for Local `llama.cpp`

Hook scripts for running **Claude Code** against single-slot (`--parallel 1`) local `llama-server` setups without context bloat or unnecessary KV cache re-prefills.

> **Note:** These hooks are functional and fail-open, but have not yet been fully evaluated across long-term workloads.
> *`claude_slot_manager.py` assumes serial (non-parallel) subagent execution against a single `llama-server` slot; set `"CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": "1"` in `settings.json` `env` alongside this setup.*

## Available Hooks

| Hook Script | Target Events | Key Features |
| :--- | :--- | :--- |
| [`read_guard.py`](read_guard.py) | `PreToolUse` (`Read`), `PostToolUse` (`Write`), `SessionStart`, `PreCompact` | Caps unsliced text reads (`<=450` lines, `<=24KB`) and PDFs (`<=24KB`), blocks binary files even when sliced, and prevents duplicate whole-reads per agent (`12h` TTL) via `blake2b` content hashes with `mtime` + relative-age proof so the model does not run defensive `stat`/slice checks. Logs telemetry to `guard.jsonl` and provides a `--stats` flag to view it. |
| [`claude_slot_manager.py`](claude_slot_manager.py) | `PreToolUse` (`Agent\|Task\|SendMessage`), `SubagentStop`, `SessionStart`, `PreCompact`, `SessionEnd` | Saves slot `0` KV state to disk (`--slot-save-path`) before serial subagents launch or resume via `SendMessage`, then restores it on `SubagentStop` or server restart—freeing `--cache-ram` to retain subagent snapshots instead of main-thread context. Auto-detects `--slot-save-path` from the running `llama-server` process, deduplicates unchanged saves, skips restore when the slot is busy, and emits a once-per-episode warning if a busy slot skips backup. |

## Why Use These Hooks Locally?

1. **Eliminate Context Bloat & Repeated Whole-File Dumps (`read_guard.py`):** Local models spend minutes re-prefilling files dumped into context twice. Enforcing sliced `Read`s (`offset`/`limit`/`pages`) and proving byte-for-byte freshness on unchanged re-reads keeps context lean without triggering follow-up `stat` or slice probes.
2. **Preserve Main-Thread KV Cache Across Subagents (`claude_slot_manager.py`):** On `--parallel 1` servers, spawning or resuming a subagent evicts the main thread's KV cache from VRAM. Offloading slot `0` to SSD on subagent entry and restoring it on exit avoids multi-minute prompt re-evaluations while leaving `--cache-ram` available for `SendMessage` subagent resumes.
3. **Fail-Open Resilience:** Both scripts exit `0` with empty output on I/O errors, lock timeouts, or malformed payloads so a hook failure never stalls Claude Code.

## State & Cleanup

* **`read_guard.py` (`state/` next to the script):** Writes per-agent fingerprint budgets (`<session_id>[_<agent_id>].json`, `12h` TTL, `1,000`-entry cap), transient `.lock`/`.tmp` files, and an auto-rotating `guard.jsonl` (`512KB` cap + `.old`); session budgets are deleted immediately on `PreCompact` or `SessionStart` (`compact`, `clear`, `/clear`), while `SessionStart` sweeps stale `.tmp` (`>1h`), `.lock` (`>24h`), and inactive state files (`>365d`). (Small and kept for potential analysis)
* **`claude_slot_manager.py` (`SAVE_DIR` / `--slot-save-path`):** Writes `main_<session_id>.bin` (KV dump), `main_<session_id>.json` (token/timestamp sidecar), `main_<session_id>.warned` Session files are deleted immediately on `SessionEnd`, `PreCompact`, or `SessionStart` (`clear`, `/clear`), with a `24h` stale sweep on `SessionStart`.


## Quick Start

1. Copy `read_guard.py` and `claude_slot_manager.py` into `~/.claude/hooks/` (or your project's `.claude/hooks/`).
2. Start `llama-server` with `--slot-save-path <dir>` — `claude_slot_manager.py` automatically detects `--slot-save-path` from the live `llama-server` process (falling back to `checkpoints/` next to the script if offline). Optionally set `LLAMA_SERVER_URL` (default `http://127.0.0.1:9931`) or `LLAMA_SLOT_SAVE_PATH` in `settings.json` `env` if you want offline cleanup/sweeps to target a custom directory while `llama-server` is stopped.
3. Add the hook entries below to `~/.claude/settings.json` (adjust script paths if stored outside `~/.claude/hooks/`).
4. *(Optional)* Run `python ~/.claude/hooks/read_guard.py --stats` to summarize blocked reads and estimated tokens saved.

## `settings.json` Configuration Example

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          { "type": "command", "command": "python ~/.claude/hooks/read_guard.py" },
          { "type": "command", "command": "python ~/.claude/hooks/claude_slot_manager.py startup" }
        ]
      }
    ],
    "PreCompact": [
      {
        "hooks": [
          { "type": "command", "command": "python ~/.claude/hooks/read_guard.py" },
          { "type": "command", "command": "python ~/.claude/hooks/claude_slot_manager.py cleanup" }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "Read",
        "hooks": [
          { "type": "command", "command": "python ~/.claude/hooks/read_guard.py" }
        ]
      },
      {
        "matcher": "Agent|Task|SendMessage",
        "hooks": [
          { "type": "command", "command": "python ~/.claude/hooks/claude_slot_manager.py pre" }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Write",
        "hooks": [
          { "type": "command", "command": "python ~/.claude/hooks/read_guard.py" }
        ]
      }
    ],
    "SubagentStop": [
      {
        "hooks": [
          { "type": "command", "command": "python ~/.claude/hooks/claude_slot_manager.py post" }
        ]
      }
    ],
    "SessionEnd": [
      {
        "hooks": [
          { "type": "command", "command": "python ~/.claude/hooks/claude_slot_manager.py cleanup" }
        ]
      }
    ]
  }
}
```
