# Qwen3.8 Claude Code Template

A streamlined Jinja chat template ([`Qwen3.8-Claude-NoVision.jinja`](Qwen3.8-Claude-NoVision.jinja)) for running **Claude Code** on **Qwen3.8** family GGUFs via `llama-server`. Adapted from [`froggeric/Qwen-Fixed-Chat-Templates`](https://huggingface.co/froggeric/Qwen-Fixed-Chat-Templates/discussions/110/files).

> [!IMPORTANT]
> Use `--reasoning-format deepseek` and `--no-reasoning-preserve`  
> `--reasoning-format deepseek` prevents raw thinking tokens from leaking into the text stream and stopping tool calls midway. Passing `--no-reasoning-preserve` frees 15–30% more usable context and matches Qwen 3.8's native training format by pruning older `<think>` traces on each new user prompt.

## Features

1. **Qwen3.8 / Swift-1.5 MTP Whitespace Parity:** Preserves `<|im_start|>user\n<tool_response>` framing, `<think>\n...\n</think>\n\n` delimiters, and exact leading user-prompt indentation (without trimming code/diff spacing) expected by Swift-1.5's MTP speculative draft head.
2. **Anthropic Header Stripping & Active-Turn Inline Effort Overrides (`parse_and_strip`):** Removes `x-anthropic-*` headers from `system`/`developer` messages and supports inline `<|think_off|>`, `<|think_low|>`, `<|think_medium|>`, and `<|think_xhigh|>` overrides in both system prompts and the active user turn (persisting across intra-turn tool loops).
3. **Parallel `tool_call_id` Sorting:** Buffers and sorts consecutive `tool` results to match the exact order of `tool_calls[].id` from the preceding assistant message.
4. **Multi-Part Reasoning & Anthropic Block Extraction (`render_reasoning` / `render_content`):** Extracts `thinking` blocks cleanly from structured assistant `content` lists (preventing historical thinking leaks into visible text), safely renders string or block-based `reasoning_content`/`reasoning`, and normalizes Anthropic `tool_reference`, `redacted_thinking`, `document`, `tool_use`, and `tool_result` blocks.
5. **Configurable `reasoning_window` Thinking Retention:** Keeps `<think>` blocks across the last `N` real user turns (`reasoning_window`, default `1`, configurable via `--chat-template-kwargs`)—including single-turn/hook-initiated sessions—while ignoring `<tool_response>`, `<system-reminder>`, and empty metadata user turns when `--no-reasoning-preserve` is active.
6. **NoVision Graceful Degradation:** Replaces image blocks with `[Image omitted - NoVision template]` on text-only runs instead of emitting raw `<|image_pad|>` tokens.
7. **Conflict-Safe `enable_thinking` & `reasoning_effort` Resolution:** Allows client-side `enable_thinking` flags to override conflicting server-level `reasoning_effort` settings (`none`/`off`/`minimal`/`max`) cleanly instead of raising template exceptions.
8. **Compaction Auto-`low` Effort:** Automatically lowers reasoning effort to `low` on Claude Code compaction prompts (even across multi-step tool calls) so the model does not exhaust Claude Code's 8,000-token `max_tokens` limit inside unclosed `<think>` blocks.

# Example Config 
(See The Main [`README.md`](../README.md) for Claude Config Settings Worth Tuning.)

**Environment:** Ryzen 5 9600X · 32 GB DDR5-6000 · RX 9060 XT 16 GB · Llama.cpp v1.2.0 b13644 (Windows x64 Vulkan)  
**llm-bench.io:** [Results](https://llm-bench.io/benchmarks/cmxzxgux700kl01nxtyh0mll1) PP 475.3 · T/S 31.7 · TTFT 1.308s

```bat
setx ANTHROPIC_MODEL "Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_XXS-mtp" >nul
setx ANTHROPIC_DEFAULT_HAIKU_MODEL "Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_XXS-mtp" >nul
setx ANTHROPIC_DEFAULT_SONNET_MODEL "Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_XXS-mtp" >nul
setx ANTHROPIC_DEFAULT_OPUS_MODEL "Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_XXS-mtp" >nul
setx CLAUDE_CODE_SUBAGENT_MODEL "Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_XXS-mtp" >nul
set GGML_VK_ENABLE_MEMORY_PRIORITY=1
llama-server ^
  -m ...\Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_XXS-mtp.gguf -ngl 99 -c 131072 ^
  --fit off --threads 6 --threads-batch 12 --parallel 1 --load-mode none --flash-attn on ^
  --temp 1.0 --top-k 20 --top-p 0.95 --min-p 0.0 --batch-size 2048 --ubatch-size 256 ^
  -ctk q8_0 -ctv q5_0 --cache-ram 8192 --checkpoint-min-step 4096 ^
  --spec-type draft-mtp,ngram-mod --spec-draft-n-max 9 --spec-draft-p-min 0.72 -ctkd q8_0 -ctvd q5_0 --timeout 900 ^
  --spec-ngram-mod-n-match 16 --spec-ngram-mod-n-min 24 ^
  --reasoning-format deepseek --no-reasoning-preserve --backend-sampling ^
  --jinja --chat-template-file ...\Qwen3.8-Claude-NoVision.jinja ^
  --metrics --slot-save-path "...\Claude Checkpoints" 
```
