# Qwen4 Claude Code Template

A custom Jinja chat template ([`Qwen4-Claude.jinja`](Qwen4-Claude.jinja)) for running **Claude Code** on **Qwen4** family GGUFs via `llama-server`. Adapted from [`Qwen4-35B-A3B-Default.jinja`](Qwen4-35B-A3B-Default.jinja).

> [!IMPORTANT]
> Use `--reasoning-format deepseek` and `--no-reasoning-preserve`  
> `--reasoning-format deepseek` prevents raw thinking tokens from leaking into the text stream and stopping tool calls midway. Passing `--no-reasoning-preserve` frees 15–30% more usable context and matches Qwen 4's native training format by pruning older `<think>` traces on each new user prompt.

## What Changed vs. Stock Qwen4 Template

1. **Anthropic Header Stripping & Inline Effort Overrides (`parse_and_strip`):** Removes `x-anthropic-*` lines (such as `x-anthropic-billing-header`) from `system` and `developer` messages while preserving surrounding formatting, saving ~100–250 tokens per turn and preventing per-request hash changes (`cch=...`) from invalidating `--cache-ram` prefix hits. Also parses and strips inline `<|think_off|>`, `<|think_low|>`, `<|think_medium|>`, and `<|think_xhigh|>` overrides in system prompts and the active user turn.
2. **Unified Initial System Block & Tool-Call Guard:** Merges `Reasoning effort`, all leading `system`/`developer` messages, and `# Tools` into a single initial `<|im_start|>system` turn to match Qwen4's native structure, and reminds the model to close `</think>` before emitting `<tool_call>` blocks.
3. **Configurable `reasoning_window` & Internal Wrapper Protection:** Defaults `preserve_thinking` / `preserve_reasoning` to `false` and retains `<think>` blocks across the last `N` real user turns (`reasoning_window`, default `1`, configurable via `--chat-template-kwargs`)—including single-turn/hook-initiated sessions—while ignoring `tool_result`-only turns and `<system-reminder>` / `<tool_output>` wrappers so active reasoning chains stay intact across tool calls.
4. **Empty Message & Pruned-Turn Guards:** Skips emitting blank `<|im_start|>system` or `<|im_start|>user` blocks if content becomes empty after header stripping, and omits empty `<think></think>` stubs on pruned historical assistant turns so Qwen 4 does not confuse `</think>` with `<|im_end|>` during multi-turn loops.
5. **Multi-Part Reasoning & Anthropic Content-Block Handling (`render_content` / `role == 'user'`):** Extracts `thinking` blocks cleanly from structured assistant `content` lists (preventing historical thinking leaks into visible text), promotes Anthropic `tool_result`-only user messages directly to native `<|im_start|>tool` turns, and normalizes `tool_reference`, `redacted_thinking`, `document`, `tool_use`, and unknown `type` blocks.
6. **Raw-String `tool_calls.arguments` Fallback (`render_tool_calls`):** Renders non-empty string `arguments` directly rather than throwing `Unexpected argument types. Expected dict.` when `/rewind` or partial retries pass unparsed JSON strings.
7. **Conflict-Safe `enable_thinking` & `reasoning_effort` Resolution:** Allows client-side `enable_thinking` flags to override conflicting server-level `reasoning_effort` settings (`none`/`off`/`minimal`/`medium`/`max`) cleanly instead of raising template exceptions.
8. **Compaction Auto-`low` Effort:** Automatically lowers reasoning effort to `low` on Claude Code compaction prompts (even across multi-step tool calls) so the model does not exhaust Claude Code's 8,000-token `max_tokens` limit inside unclosed `<think>` blocks.

# Example Config 
(See The Main [`README.md`](../README.md) for Claude Config Settings Worth Tuning.)

**Environment:** Ryzen 5 9600X · 32 GB DDR5-6000 · RX 9060 XT 16 GB · Llama.cpp v1.2.0 b13644 (Windows x64 Vulkan)  
**llm-bench.io:** [Results](https://llm-bench.io/benchmarks/cmxzyaav600lr01nx50l575fs) PP 874.3 · T/S 68.5 · TTFT 0.670s

```bat
setx ANTHROPIC_MODEL "Qwen4-35B-A3B-GSQ-RCO-IQ3_S" >nul
setx ANTHROPIC_DEFAULT_HAIKU_MODEL "Qwen4-35B-A3B-GSQ-RCO-IQ3_S" >nul
setx ANTHROPIC_DEFAULT_SONNET_MODEL "Qwen4-35B-A3B-GSQ-RCO-IQ3_S" >nul
setx ANTHROPIC_DEFAULT_OPUS_MODEL "Qwen4-35B-A3B-GSQ-RCO-IQ3_S" >nul
setx CLAUDE_CODE_SUBAGENT_MODEL "Qwen4-35B-A3B-GSQ-RCO-IQ3_S" >nul
set GGML_VK_ASYNC_USE_TRANSFER_QUEUE=1
set GGML_VK_ENABLE_MEMORY_PRIORITY=1
llama-server ^
  -m ...\Qwen4-35B-A3B-GSQ-RCO-IQ3_S-00001-of-00002.gguf -c 262144 ^
  --ple ...\Qwen4-35B-A3B-engram-Q8_0.gguf ^
  --alias "Qwen4-35B-A3B-GSQ-RCO-IQ3_S" --fit off -ngl 99 --load-mode none ^
  -ot per_layer_token_embd=CPU --n-cpu-moe 24 --moe-cache-mib 2304 -ctk q8_0 -ctv q5_0 ^
  --threads 6 --threads-batch 12 --parallel 1 --flash-attn on --checkpoint-min-step 8192 ^
  --temp 1.0 --top-k 20 --top-p 0.95 --min-p 0.0 --batch-size 4096 --ubatch-size 1024 ^
  --spec-type draft-mtp,ngram-mod --spec-draft-n-max 3 -ctkd q8_0 -ctvd q5_0 ^
  --spec-ngram-mod-n-match 16 --spec-ngram-mod-n-min 24 ^
  --cache-ram 4096 --timeout 900 --reasoning-format deepseek --no-reasoning-preserve ^
  --jinja --chat-template-file ...\Qwen4-Claude.jinja --backend-sampling ^
  --mmproj ...\Qwen4-35B-A3B-mmproj-Q8_0.gguf --no-mmproj-offload --image-max-tokens 2048 --image-min-tokens 1024 ^
  --metrics --slot-save-path "...\Claude Checkpoints" 
```
