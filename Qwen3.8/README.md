# Qwen3.8 / Swift-1.5 Claude Code Template (`Qwen3.8-Claude-NoVision.jinja`)

Custom Jinja chat template for running **Qwen3.8** and **Swift-1.5-Qwen3.8-27B** models with **Claude Code** via `llama-server`'s Anthropic `/v1/messages` API.

## Features

1. **Qwen3.8 / Swift-1.5 MTP Whitespace Parity:** Preserves `<|im_start|>user\n<tool_response>` framing and `<think>\n...\n</think>\n\n` delimiters expected by Swift-1.5's MTP speculative draft head.
2. **Anthropic Header Stripping & Inline Effort Overrides (`parse_and_strip`):** Removes `x-anthropic-*` headers from `system`/`developer` messages and supports inline `<|think_off|>`, `<|think_low|>`, `<|think_medium|>`, and `<|think_xhigh|>` overrides.
3. **Parallel `tool_call_id` Sorting:** Buffers and sorts consecutive `tool` results to match the exact order of `tool_calls[].id` from the preceding assistant message.
4. **List-Safe Reasoning Extraction (`render_reasoning`):** Safely renders `reasoning_content` / `reasoning` whether passed as a plain string or structured content blocks.
5. **Active-Turn Thinking Retention (`<system-reminder>` & `<tool_response>` Guard):** Keeps reasoning alive across multi-step tool loops and injected `<system-reminder>` user turns when `--no-reasoning-preserve` is active.
6. **NoVision Graceful Degradation:** Replaces image blocks with `[Image omitted - NoVision template]` on text-only runs instead of emitting raw `<|image_pad|>` tokens.

## Recommended `llama-server` Invoke

Example tuned for **16GB VRAM + 32GB DDR5** (`112K` context, `q4_0`/`q4_1` KV cache, MTP depth `9`):

```bat
llama-server ^
  -m D:\Models\huggingface\1\Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_XXS-mtp.gguf ^
  --alias Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_XXS-mtp ^
  -ngl all -c 114688 --fit off ^
  --threads 6 --parallel 1 --load-mode none --flash-attn on ^
  --temp 1 --top-k 20 --top-p 0.95 --min-p 0.0 ^
  --batch-size 1024 --ubatch-size 512 ^
  --cache-type-k q4_0 --cache-type-v q4_1 --cache-ram 14336 --checkpoint-min-step 16384 ^
  --spec-type draft-mtp --spec-draft-n-max 9 --spec-draft-p-min 0.72 --timeout 900 ^
  --reasoning-format deepseek --reasoning-effort xhigh --no-reasoning-preserve --reasoning-budget 12288 ^
  --reasoning-budget-message "Thinking budget reached. Proceed with the best action or response now." ^
  --jinja --chat-template-file D:\Models\huggingface\1\Qwen3.8-Claude-NoVision.jinja ^
  --metrics --slot-save-path "D:\Models\Claude Checkpoints"
```

## Changelog
* **`v1.4`** — Added parallel `tool_call_id` result sorting, list-safe `render_reasoning()` macro, `enable_thinking=false` conflict validation, and empty unknown-role guard.
* **`v1.3`** — Added `<system-reminder>` boundary detection, `x-anthropic-*` header stripping, and inline `<|think_*|>` effort tags.
