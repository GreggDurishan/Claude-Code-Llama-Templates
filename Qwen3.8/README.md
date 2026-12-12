# Qwen3.8 Claude Code Template

A streamlined Jinja chat template ([`Qwen3.8-Claude-NoVision.jinja`](Qwen3.8-Claude-NoVision.jinja)) for running **Claude Code** on **Qwen3.8** family GGUFs via `llama-server`. Adapted from [`froggeric/Qwen-Fixed-Chat-Templates`](https://huggingface.co/froggeric/Qwen-Fixed-Chat-Templates/discussions/110/files).

> [!IMPORTANT]
> Use `--reasoning-format deepseek` and `--no-reasoning-preserve`  
> `--reasoning-format deepseek` prevents raw thinking tokens from leaking into the text stream and stopping tool calls midway. Passing `--no-reasoning-preserve` frees 15–30% more usable context and matches Qwen 3.8's native training format by pruning older `<think>` traces on each new user prompt.

## Features

1. **Qwen3.8 / Swift-1.5 MTP Whitespace Parity:** Preserves `<|im_start|>user\n<tool_response>` framing and `<think>\n...\n</think>\n\n` delimiters expected by Swift-1.5's MTP speculative draft head.
2. **Anthropic Header Stripping & Inline Effort Overrides (`parse_and_strip`):** Removes `x-anthropic-*` headers from `system`/`developer` messages and supports inline `<|think_off|>`, `<|think_low|>`, `<|think_medium|>`, and `<|think_xhigh|>` overrides.
3. **Parallel `tool_call_id` Sorting:** Buffers and sorts consecutive `tool` results to match the exact order of `tool_calls[].id` from the preceding assistant message.
4. **List-Safe Reasoning Extraction (`render_reasoning`):** Safely renders `reasoning_content` / `reasoning` whether passed as a plain string or structured content blocks.
5. **Configurable `reasoning_window` Thinking Retention:** Keeps `<think>` blocks across the last `N` real user turns (`reasoning_window`, default `1`, configurable via `--chat-template-kwargs`) while ignoring `<tool_response>`, `<system-reminder>`, and empty metadata user turns when `--no-reasoning-preserve` is active.
6. **NoVision Graceful Degradation:** Replaces image blocks with `[Image omitted - NoVision template]` on text-only runs instead of emitting raw `<|image_pad|>` tokens.

## Differences From Upstream (`qwen3.8-froggeric-v22.5`)

1. **NoVision Image Handling:** Replaces image and `image_url` blocks with `[Image omitted - NoVision template]` instead of emitting `<|vision_start|><|image_pad|><|vision_end|>` tokens, preventing crashes or raw placeholder leakage when running text-only GGUFs without an `mmproj` file.
2. **Anthropic Header Stripping & Consecutive System Merging:** Strips `x-anthropic-*` metadata lines (such as `x-anthropic-billing-header`) from `system` and `developer` messages and merges consecutive system blocks into a single `<|im_start|>system` header to keep KV-cache prefixes static across turns.
3. **Configurable `reasoning_window` & `<system-reminder>` Protection:** Replaces the single-turn cutoff with a configurable sliding window (`reasoning_window`, default `1`) and ignores `<tool_response>`, `<system-reminder>`, and empty/`<|think_*|>`-only user messages when computing `ns.cutoff`, keeping `<think>` blocks intact across multi-step tool calls when `--no-reasoning-preserve` is active.
4. **Collapsed `<think>\n\n</think>\n\n` Stubs on Prior Turns:** Replaces stripped reasoning on older turns with empty `<think>\n\n</think>\n\n` stubs (and removes `<think>` / `<thinking>` tag variants) to stay aligned with Qwen3.8's native thinking layout while freeing context.
5. **Parallel `tool_call_id` Result Sorting:** Buffers consecutive `tool` messages and reorders them to match the exact sequence of `tool_calls[].id` from the preceding assistant turn.
6. **List-Safe Reasoning & `preserve_thinking` Default:** Adds a dedicated `render_reasoning()` macro (handling both strings and structured reasoning block lists), validates `enable_thinking=false` against conflicting `reasoning_effort` values, and defaults `preserve_thinking` to `false` for Claude Code's multi-turn context limits.
7. **Streamlined Tool-Call Rendering:** Standardizes on Qwen's native XML `<tool_call>` format and removes unused upstream bloat (`tool_call_format == 'json'`, `max_tool_arg_chars` / `max_tool_response_chars` truncation, `auto_disable_thinking_with_tools`, and `⚠️ SYSTEM WARNING` error-injection heuristics).

# Example Config 
(See The Main [`README.md`](../README.md) for Claude Config Settings Worth Tuning.)

**Environment:** Ryzen 5 9600X · 32 GB DDR5-6000 · RX 9060 XT 16 GB · Llama.cpp v1.1.1 b13132 (Windows x64 Vulkan)  
**llm-bench.io:** [Results](https://llm-bench.io/benchmarks/cmxgwuzgo01sp01mo8i9q3eku) PP 476.2 · T/S 33.1 · TTFT 1.303s

```bat
llama-server ^
  -m ...\Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_XXS-mtp.gguf -ngl 99 -c 131072 ^
  --fit off --threads 6 --threads-batch 12 --parallel 1 --load-mode auto --flash-attn on ^
  --temp 1 --top-k 20 --top-p 0.95 --min-p 0.0 --batch-size 2048 --ubatch-size 256 ^
  --cache-type-k q8_0 --cache-type-v q5_0 --cache-ram 14336 ^
  --spec-type draft-mtp --spec-draft-n-max 9 --spec-draft-p-min 0.72 --timeout 900 ^
  --reasoning-format deepseek --reasoning-effort xhigh --no-reasoning-preserve --reasoning-budget 14336 ^
  --reasoning-budget-message "Thinking budget reached. Proceed with the best action or response now." ^
  --jinja --chat-template-file ...\Qwen3.8-Claude-NoVision.jinja ^
  --metrics --slot-save-path "...\Claude Checkpoints" 
```
