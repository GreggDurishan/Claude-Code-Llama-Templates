# Claude-Code-Llama-Templates

Custom Jinja chat templates for running **Claude Code** against local LLMs via `llama.cpp`
## Available Templates

| Model Family | Template File | Key Features |
| :--- | :--- | :--- |
| **Muse-Glimmer-1.5 (e.g., Muse-Glimmer-1.5-30B)** | [`Muse-Glimmer-1.5-Claude.jinja`](Glimmer1.5/Muse-Glimmer-1.5-Claude.jinja) ([Guide](Glimmer1.5/README.md)) | Adapted from [`the default Muse-Glimmer-1.5 template`](Glimmer1.5/Muse-Glimmer-1.5-Default.jinja). Preserves native `to=self` / `to=user` recipient routing and `<atem:function_calls>` framing for DFlash2 speculative decoding, strips `x-anthropic-*` headers, promotes `tool_result`-only user messages to `<\|start\|>tool`, and prunes older `to=self` traces via `reasoning_window`. |
| **Qwen4 (e.g., Qwen4-35B-A3B)** | [`Qwen4-Claude.jinja`](Qwen4/Qwen4-Claude.jinja) ([Guide](Qwen4/README.md)) | Adapted from [`the default Qwen4-35B-A3B template`](Qwen4/Qwen4-35B-A3B-Default.jinja). Preserves native Qwen4 MTP token boundaries (`~90%` acceptance), strips `x-anthropic-*` billing headers, preserves mid-task `<think>` across `<system-reminder>` injections, and hardens `/rewind` tool calls. |
| **Qwen3.8 / Swift-1.5 (27B)** | [`Qwen3.8-Claude-NoVision.jinja`](Qwen3.8/Qwen3.8-Claude-NoVision.jinja) ([Guide](Qwen3.8/README.md)) | Adapted from [`froggeric/Qwen-Fixed-Chat-Templates`](https://huggingface.co/froggeric/Qwen-Fixed-Chat-Templates/discussions/110/files). Preserves Qwen3.8/Swift-1.5 MTP `<think>\n` formatting, strips `x-anthropic-*` headers, sorts parallel `tool_call_id` responses, supports inline `<\|think_*\|>` overrides, and safely omits images on text-only runs. |
| **Utilities (Claude Code Hooks)** |  [`read_guard.py`](Util/read_guard.py) & [`claude_slot_manager.py`](Util/claude_slot_manager.py) ([Guide](Util/README.md)) | (Beta) Companion hook scripts (`read_guard.py` and `claude_slot_manager.py`) that enforce sliced reads, block unchanged duplicate whole-file reads, and checkpoint/restore slot `0` KV state across subagents on `--parallel 1` servers. |

## Why Use Custom Templates With Claude Code?

1. **Static KV Prefix Caching (`x-anthropic-*` Stripping):** Claude Code injects per-request `x-anthropic-billing-header` metadata into system messages. Stripping those lines saves ~100–250 tokens per session and prevents hash changes from invalidating `--cache-ram` prefix hits.
2. **Mid-Task Reasoning Retention (`<system-reminder>` Guard):** When running with `--no-reasoning-preserve`, stock templates treat injected `<system-reminder>` user messages as new human turns and wipe the model's active `<think>` chain mid-loop. These templates ignore `<system-reminder>` boundaries so reasoning stays intact until the next real user message.
3. **`/rewind` & Tool-Call Resilience:** Gracefully handles raw-string `tool_calls.arguments`, parallel out-of-order tool results, and extra Anthropic content blocks (`thinking`, `redacted_thinking`, `document`, `tool_use`, `tool_result`) without throwing Jinja exceptions.
4. **MTP Speculative Decoding Compatibility:** Keeps exact whitespace and special-token framing per architecture so built-in MTP draft heads maintain high acceptance rates.
5. Automatically lowers reasoning effort to low on compaction prompts so the model does not exhaust Claude Code's 8,000-token max_tokens limit inside unclosed blocks.

## Quick Start

1. Download or clone the `.jinja` file for your model.
2. Pass `--jinja --chat-template-file <path-to-template.jinja>` to `llama-server` (see each subfolder's `README.md` for recommended flags).

## Settings to Consider When Running Claude Locally

Consider configuring these keys in `~/.claude/settings.json`, `CLAUDE.md`, and other configs:
* **Configure effort level in Claude Code, not `llama-server`:** E.g., set `"effortLevel": "xhigh"` in `settings.json` instead of passing `--reasoning-effort xhigh` in your launch script so lightweight helper calls can run at lower effort, you can change effort on the fly with `/effort`, or you can tailor effort per custom agent.
* **Endpoint & Model Routing (`env`):** `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_OPUS_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL`, `CLAUDE_CODE_SUBAGENT_MODEL`
* **Context & Output Sizing (`env` / `modelSettings`):** `CLAUDE_CODE_DISABLE_1M_CONTEXT`, `autoCompactWindow` (or `CLAUDE_CODE_AUTO_COMPACT_WINDOW`), `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`, `CLAUDE_CODE_MAX_OUTPUT_TOKENS`
* **KV-Cache & Traffic Hygiene (`env`):** `CLAUDE_CODE_ATTRIBUTION_HEADER`, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`, `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`, `DISABLE_NON_ESSENTIAL_MODEL_CALLS`
* **Single-Slot Concurrency & Timeouts (`env`):** `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`, `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`, `API_TIMEOUT_MS`, `CLAUDE_STREAM_IDLE_TIMEOUT_MS`
* **Prompt & Tool Bloat Reduction (root):** `includeGitInstructions` (replace with a trimmed-down version in `CLAUDE.md`), and `showClearContextOnPlanAccept`
* Deny Anthropic's cloud-only `WebSearch`/`WebFetch` tools and instruct Claude in `CLAUDE.md` to use [`playwright-cli`](https://github.com/microsoft/playwright-cli) (with targeted in-page extraction) so web lookups work locally without dumping raw pages into context
* Add a lightweight `PreToolUse` `Read` hook script (`read_guard.py`) to cap whole-file line/byte sizes, block binary images on text-only setups, and enforce sliced reads. Claude Code can generate one for your setup 
* Disable graphics/hardware acceleration in open browsers (e.g., Firefox, Chrome, Edge) to save VRAM 
* **Windows Terminal Software Rendering:** Add `"softwareRendering": true` to the root object of Windows Terminal's `settings.json` to save VRAM 
* Set `HKCU\SOFTWARE\Microsoft\Avalon.Graphics\DisableHWAcceleration` (`REG_DWORD = 1`) to force minimized WPF system-tray utilities (such as [FanControl](https://getfancontrol.com) or VPN clients) to help prevent DWM.exe retaining orphaned DirectComposition surfaces in dedicated VRAM and bloating
* **Build a custom status line:** Use [statusline.cc](https://www.statusline.cc/) to visually configure a lightweight Bash `~/.claude/statusline.sh` script to your liking, and then have Claude amend it until it works. See [mine](Util/statusline.sh) for example (Powershell-only, not ideal in cmd). 
![Custom Claude Code Status Line](Util/statusline.jpg)
