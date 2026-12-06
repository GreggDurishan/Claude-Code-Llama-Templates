# Qwen4 Claude Code Template

A custom Jinja chat template ([`Qwen4-Claude.jinja`](Qwen4-Claude.jinja)) for running **Claude Code** on **Qwen4** family GGUFs via `llama-server`. Adapted from [`Qwen4-35B-A3B-Default.jinja`](Qwen4-35B-A3B-Default.jinja).

> [!IMPORTANT]
> Use `--reasoning-format deepseek` and `--no-reasoning-preserve`  
> `--reasoning-format deepseek` prevents raw thinking tokens from leaking into the text stream and stopping tool calls midway. Passing `--no-reasoning-preserve` frees 15–30% more usable context and matches Qwen 4's native training format by pruning older `<think>` traces on each new user prompt.

## What Changed vs. Stock Qwen4 Template

1. **Anthropic Header Stripping (`strip_anthropic`):** Removes `x-anthropic-*` lines (such as `x-anthropic-billing-header`) from `system` and `developer` messages while preserving the rest of the message's exact whitespace, saving ~100–250 tokens per turn and preventing per-request hash changes (`cch=...`) from invalidating `--cache-ram` prefix hits.
2. **`<system-reminder>` Turn-Boundary Protection:** When `--no-reasoning-preserve` is active, ignores injected `<system-reminder>...</system-reminder>` user messages when locating the active turn (`ns.last_user`) so Qwen4 keeps its `<think>` chain intact across mid-task reminders.
3. **Empty Message Guards:** Skips emitting blank `<|im_start|>system` or `<|im_start|>user` blocks if content becomes empty after header stripping.
4. **Anthropic Content-Block Fallbacks (`render_content`):** Adds graceful fallbacks for `thinking`, `redacted_thinking`, `tool_use`, `tool_result`, `document`, and unknown `type` blocks instead of raising exceptions.
5. **Raw-String `tool_calls.arguments` Fallback (`render_tool_calls`):** Renders non-empty string `arguments` directly rather than throwing `Unexpected argument types. Expected dict.` when `/rewind` or partial retries pass unparsed JSON strings.

# Example Config 
(See The Main [`README.md`](../README.md) for Claude Config Settings Worth Tuning.)

**Environment:** Ryzen 5 9600X · 32 GB DDR5-6000 · RX 9060 XT 16 GB · Llama.cpp v1.1.1 b13023 (Windows x64 Vulkan)  
**llm-bench.io:** [Results](https://llm-bench.io/benchmarks/cmxbpeykw07cj01lm8q1jets6) PP 395.1 · T/S 45.4 · TTFT 1.484s

```bat
llama-server ^
  -m ...\Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf -c 131072 ^
  --alias "Qwen4-35B-A3B-UD-Q4_K_M" --fit off -ngl 99 ^
  -ot per_layer_token_embd=CPU --n-cpu-moe 26 --moe-cache-mib 1536 ^
  --load-mode none --lazy-mode on ^
  --threads 6 --threads-batch 12 --parallel 1 --flash-attn on ^
  --temp 1.0 --top-k 20 --top-p 0.95 --min-p 0.0 --batch-size 2048 --ubatch-size 1024 ^
  --cache-type-k q8_0 --cache-type-v q8_0 --cache-ram 4096 --checkpoint-min-step 16384 ^
  --spec-type draft-mtp --spec-draft-n-max 2 --timeout 900 ^
  --reasoning-format deepseek --reasoning-effort xhigh --no-reasoning-preserve --reasoning-budget 12288 ^
  --reasoning-budget-message "Thinking budget reached. Proceed with the best action or response now." ^
  --jinja --chat-template-file ...\Qwen4-Claude.jinja ^
  --mmproj ...\mmproj-BF16.gguf --no-mmproj-offload --image-max-tokens 4096 --image-min-tokens 1024 ^
  --metrics --slot-save-path "...\Claude Checkpoints" 
```
