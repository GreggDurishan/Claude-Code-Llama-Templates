# Muse-Glimmer-1.5 Claude Code Template

A custom Jinja chat template ([`Muse-Glimmer-1.5-Claude.jinja`](Muse-Glimmer-1.5-Claude.jinja)) for running **Claude Code** on **Muse-Glimmer-1.5** family GGUFs via `llama-server`. Adapted from [`Muse-Glimmer-1.5-Default.jinja`](Muse-Glimmer-1.5-Default.jinja).

> [!IMPORTANT]
> Use `--no-reasoning-preserve` (`--reasoning-format deepseek` is unneeded for Glimmer, unlike Qwen)  
> Passing `--no-reasoning-preserve` activates the template's sliding `reasoning_window` so older `to=self` traces are pruned on each new user prompt.  

## What Changed vs. Stock Muse-Glimmer-1.5 Template

1. **Anthropic Header Stripping & Inline Effort Overrides (`parse_and_strip`):** Removes `x-anthropic-*` lines (such as `x-anthropic-billing-header`) from `system` and `developer` messages while preserving surrounding formatting, saving ~100–250 tokens per turn and preventing per-request hash changes (`cch=...`) from invalidating `--cache-ram` prefix hits. Also parses and strips inline `<|think_off|>`, `<|think_on|>`, `<|think_low|>`, `<|think_medium|>`, `<|think_high|>`, and `<|think_xhigh|>` overrides in leading system prompts and the active user turn.
2. **Unified Initial System Block & Native Recipient/Tool Framing:** Merges all leading `system`/`developer` messages, tool schemas, `Reasoning strength: 8|32|256|512.`, and `# Valid recipients:` into a single initial `<|start|>system<|message|>...<|eot|>` turn while preserving Glimmer's native `<|start|>`, `to=self` / `to=commentary` / `to=user`, and `<atem:function_calls>` token structure for DFlash2 speculative decoding parity.
3. **Configurable `reasoning_window` & Internal Wrapper Protection:** Defaults `preserve_thinking` / `preserve_reasoning` to `false` and retains `<|start|>assistant to=self<|message|>...<|eom|>` reasoning traces across the last `N` real user turns (`reasoning_window`, default `1`, configurable via `--chat-template-kwargs`)—including single-turn/hook-initiated sessions—while ignoring `<tool_output>` and `<system-reminder>` wrappers so active reasoning chains stay intact across intra-turn tool loops.
4. **Empty Message Guards & Safe Tool-Name Resolution:** Skips emitting blank `<|start|>system` or `<|start|>user` blocks if content becomes empty after header stripping, sorts consecutive parallel `tool` responses by matching `tool_call_id`, and falls back to `'tool'` instead of throwing an exception if a compacted `tool` message lacks both `name` and a matching `tool_call_id`.
5. **Multi-Part Reasoning & Anthropic Content-Block Handling (`render_content` / `role == 'user'`):** Extracts `thinking` blocks cleanly from structured assistant `content` lists into `to=self` without leaking into visible `to=commentary` / `to=user` output, promotes Anthropic `tool_result`-only user messages directly to native `<|start|>tool <name><|message|><tool_output name="...">` turns, preserves `<|patch|>` / `<|video|>` multimodal placeholders, and normalizes `tool_reference`, `redacted_thinking`, `document`, `tool_use`, and unknown `type` blocks.
6. **Raw-String `tool_calls.arguments` Fallback (`render_atem`):** Renders non-empty serialized JSON string `arguments` directly inside `<atem:invoke>` rather than throwing `This chat template requires tool_call.function.arguments to be a dict (mapping)...` when proxies or `/rewind` retries pass unparsed JSON strings.
7. **Conflict-Safe `enable_thinking` & `reasoning_effort` Resolution:** Allows client-side `enable_thinking` flags to override conflicting server-level `reasoning_effort` settings (`none`/`off`/`minimal`/`medium`/`high`/`xhigh`/`max`) cleanly—removing `"self"` from `# Valid recipients` and prefilling `<|start|>assistant to=user<|message|>` when thinking is disabled instead of raising template exceptions.
8. **Compaction Auto-`low` Effort:** Automatically lowers `Reasoning strength` to `8` (`low`) on Claude Code compaction prompts (persisting across multi-step tool calls) so the model does not exhaust Claude Code's 8,000-token `max_tokens` limit inside unclosed `to=self` reasoning blocks.

# Example Config 
(See The Main [`README.md`](../README.md) for Claude Config Settings Worth Tuning.)

**Environment:** Ryzen 5 9600X · 32 GB DDR5-6000 · RX 9060 XT 16 GB · Llama.cpp v1.2.0 b13644 (Windows x64 Vulkan)  
**llm-bench.io:** [Results](https://llm-bench.io/benchmarks/cmxzz8f6w000l01mm95nc0i8s) PP 554.2 · T/S 29.7 · TTFT 1.287s

```bat
setx ANTHROPIC_MODEL "Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS" >nul
setx ANTHROPIC_DEFAULT_HAIKU_MODEL "Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS" >nul
setx ANTHROPIC_DEFAULT_SONNET_MODEL "Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS" >nul
setx ANTHROPIC_DEFAULT_OPUS_MODEL "Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS" >nul
setx CLAUDE_CODE_SUBAGENT_MODEL "Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS" >nul
set GGML_VK_ENABLE_MEMORY_PRIORITY=1
llama-server ^
  -m ...\Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS.gguf -c 262144 ^
  --alias "Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS" -ngl 99 --load-mode none -ctk f8_e4m3 -ctv f8_e4m3 ^
  --fit off --threads 6 --threads-batch 12 --parallel 1 --flash-attn on ^
  --temp 1.0 --top-k 64 --top-p 0.95 --min-p 0.0 --batch-size 4096 --ubatch-size 512 ^
  --model-draft ...\dflash-Muse-Glimmer-1.5-30B-Q4_0.gguf ^
  --spec-type draft-dflash,ngram-mod --spec-draft-n-max 15 --spec-draft-n-ubatch 128 -ngld 99 ^
  --spec-ngram-mod-n-match 16 --spec-ngram-mod-n-min 24 ^
  --cache-ram 4096 --timeout 900 --jinja --chat-template-file ...\Muse-Glimmer-1.5-Claude.jinja ^
  --no-reasoning-preserve --backend-sampling ^
  --mmproj ...\mmproj-Muse-Glimmer-1.5-30B-INT4.gguf --no-mmproj-offload --image-max-tokens 1024 --image-min-tokens 512 ^
  --metrics --slot-save-path "...\Claude Checkpoints" 
```
