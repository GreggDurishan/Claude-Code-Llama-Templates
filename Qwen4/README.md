# Qwen4 Claude Code Template (`Qwen4-Claude-NoVision.jinja`)

Custom Jinja chat template for running **Qwen4** models (tested on `Qwen4-35B-A3B-UD-Q4_K_M`, `llama.cpp` `b12977+`) with **Claude Code** via `llama-server`'s Anthropic `/v1/messages` API.

## What Changed vs. Stock Qwen4 Template

1. **Anthropic Header Stripping (`strip_anthropic`):** Removes `x-anthropic-*` lines (such as `x-anthropic-billing-header`) from `system` and `developer` messages, saving ~100–250 tokens per turn and preventing per-request hash changes (`cch=...`) from invalidating `--cache-ram` prefix hits.
2. **`<system-reminder>` Turn Boundary Guard:** When `--no-reasoning-preserve` is active, ignores injected `<system-reminder>...</system-reminder>` user messages when locating the active turn (`ns.last_user`) so Qwen4 keeps its `<think>` chain intact across mid-task reminders.
3. **Empty Message Guards:** Skips emitting blank `<|im_start|>system` or `<|im_start|>user` blocks if content becomes empty after stripping headers.
4. **Anthropic Content & Tool-Argument Fallbacks:** Adds graceful fallbacks for `thinking`, `redacted_thinking`, `tool_use`, `tool_result`, and `document` blocks, plus raw-string `tool_calls.arguments` during `/rewind` or partial retries.
5. **Exact Native MTP Token Layout:** Preserves Qwen4's native `<|im_start|>tool` and tight `<think>...</think>` formatting (`~88–95%` MTP speculative draft acceptance).

## Recommended `llama-server` Invoke

Example tuned for **16GB VRAM + 32GB DDR5** (128K context, `q8_0` KV cache, built-in MTP draft head, automatic GPU/CPU MoE layer fitting):

```bat
llama-server ^
  -m D:\Models\huggingface\1\Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf ^
  --alias Qwen4-35B-A3B-UD-Q4_K_M ^
  -c 131072 --fit on --fit-target 512 ^
  --load-mode mmap --lazy-mode on ^
  --threads 6 --threads-batch 12 --parallel 1 --flash-attn on ^
  --temp 1.0 --top-k 20 --top-p 0.95 --min-p 0.0 ^
  --batch-size 1024 --ubatch-size 1024 ^
  --cache-type-k q8_0 --cache-type-v q8_0 --cache-ram 2048 --checkpoint-min-step 16384 ^
  --spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-p-min 0.72 --timeout 900 ^
  --reasoning-format deepseek --reasoning-effort high --no-reasoning-preserve --reasoning-budget 16384 ^
  --reasoning-budget-message "Thinking budget reached. Proceed with the best action or response now." ^
  --jinja --chat-template-file D:\Models\huggingface\1\Qwen4-Claude-NoVision.jinja ^
  --metrics --slot-save-path "D:\Models\Claude Checkpoints"
```

### Key Flag Notes
* **Do not pair `-ngl all` or `-ot` with `--fit on`:** Passing user layer/tensor overrides causes `llama-server` to abort `--fit on` and overflow into Windows Shared GPU Memory.
* **`--spec-draft-n-max 2`:** Matches Qwen4's 1-layer MTP head (`~95%` pos-1 / `~39%` pos-2 acceptance).
* **`--reasoning-budget 16384`:** Pairs with `"CLAUDE_CODE_MAX_OUTPUT_TOKENS": "22528"` in Claude Code (`16,384` thinking + `6,144` visible code/tool output).

## Changelog
* **`v1.0`** — Initial release based on upstream `qwen4exp` template with `strip_anthropic`, `<system-reminder>` boundary protection, empty-message guards, and `/rewind` fallbacks.
