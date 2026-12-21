# Qwen4 Claude Code Template

A custom Jinja chat template ([`Qwen4-Claude.jinja`](Qwen4-Claude.jinja)) for running **Claude Code** on **Qwen4** family GGUFs via `llama-server`. Adapted from [`Qwen4-35B-A3B-Default.jinja`](Qwen4-35B-A3B-Default.jinja).

> [!IMPORTANT]
> Use `--reasoning-format deepseek` and `--no-reasoning-preserve`  
> `--reasoning-format deepseek` prevents raw thinking tokens from leaking into the text stream and stopping tool calls midway. Passing `--no-reasoning-preserve` frees 15–30% more usable context and matches Qwen 4's native training format by pruning older `<think>` traces on each new user prompt.

## What Changed vs. Stock Qwen4 Template

1. **Anthropic Header Stripping (`strip_anthropic`):** Removes `x-anthropic-*` lines (such as `x-anthropic-billing-header`) from `system` and `developer` messages while preserving surrounding formatting, saving ~100–250 tokens per turn and preventing per-request hash changes (`cch=...`) from invalidating `--cache-ram` prefix hits.
2. **Unified Initial System Block:** Merges `Reasoning effort`, all leading `system`/`developer` messages, and `# Tools` into a single initial `<|im_start|>system` turn to match Qwen4's native structure.
3. **Configurable `reasoning_window` & `<system-reminder>` Protection:** When `--no-reasoning-preserve` is active, retains `<think>` blocks across the last `N` real user turns (`reasoning_window`, default `1`, configurable via `--chat-template-kwargs`) while ignoring injected `<system-reminder>...</system-reminder>` and empty metadata user messages so active reasoning chains stay intact across tool calls.
4. **Empty Message Guards:** Skips emitting blank `<|im_start|>system` or `<|im_start|>user` blocks if content becomes empty after header stripping.
5. **Anthropic Content-Block Fallbacks (`render_content`):** Adds graceful fallbacks for `thinking`, `redacted_thinking`, `tool_use`, `tool_result`, `document`, and unknown `type` blocks instead of raising exceptions.
6. **Raw-String `tool_calls.arguments` Fallback (`render_tool_calls`):** Renders non-empty string `arguments` directly rather than throwing `Unexpected argument types. Expected dict.` when `/rewind` or partial retries pass unparsed JSON strings.
7. Allow client-side enable_thinking flags to override server-level reasoning_effort settings instead of raising template exceptions
8. Automatically lowers reasoning effort to low on compaction prompts so the model does not exhaust Claude Code's 8,000-token max_tokens limit inside unclosed <think> blocks.

# Example Config 
(See The Main [`README.md`](../README.md) for Claude Config Settings Worth Tuning.)

**Environment:** Ryzen 5 9600X · 32 GB DDR5-6000 · RX 9060 XT 16 GB · Llama.cpp v1.2.0 b13581 (Windows x64 Vulkan)  
**llm-bench.io:** [Results](https://llm-bench.io/benchmarks/cmxxnx6mp02m801o5xug9rw0e) PP 949.1 · T/S 71.6 · TTFT 0.618s

```bat
llama-server ^
  -m ...\Qwen4-35B-A3B-GSQ-RCO-IQ3_S-00001-of-00002.gguf -c 262144 ^
  --ple ...\Qwen4-35B-A3B-engram-Q8_0.gguf ^
  --alias "Qwen4-35B-A3B-GSQ-RCO-IQ3_S" --fit off -ngl 99 --load-mode none ^
  -ot per_layer_token_embd=CPU --n-cpu-moe 24 --moe-cache-mib 2304 -ctk q8_0 -ctv q5_0 ^
  --threads 6 --threads-batch 12 --parallel 1 --flash-attn on --checkpoint-min-step 8192 ^
  --temp 1.0 --top-k 20 --top-p 0.95 --min-p 0.0 --batch-size 4096 --ubatch-size 1024 ^
  --spec-type draft-mtp,ngram-mod --spec-draft-n-max 2 -ctkd q8_0 -ctvd q5_0 ^
  --cache-ram 4096 --timeout 900 --reasoning-format deepseek --reasoning-effort xhigh --no-reasoning-preserve ^
  --jinja --chat-template-file ...\Qwen4-Claude.jinja --reasoning-budget 18432 ^
  --reasoning-budget-message "Thinking budget reached. Proceed with the best action or response now." ^
  --mmproj ...\Qwen4-35B-A3B-mmproj-Q8_0.gguf --no-mmproj-offload --image-max-tokens 2048 --image-min-tokens 1024 ^
  --metrics --slot-save-path "...\Claude Checkpoints" 
```
