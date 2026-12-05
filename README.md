\# claude-code-llama-templates



Custom Jinja chat templates for running \*\*Claude Code\*\* against local LLMs via `llama.cpp` (`llama-server`'s Anthropic `/v1/messages` endpoint).



\## Available Templates



| Model Family | Template File | Key Features |

| :--- | :--- | :--- |

| \*\*Qwen4 (e.g., Qwen4-35B-A3B)\*\* | \[`Qwen4/Qwen4-Claude-NoVision.jinja`](Qwen4/Qwen4-Claude-NoVision.jinja) (\[Guide](Qwen4/README.md)) | Preserves native Qwen4 MTP token boundaries (`\~90%` acceptance), strips `x-anthropic-\*` billing headers, preserves mid-task `<think>` across `<system-reminder>` injections, and hardens `/rewind` tool calls. |

| \*\*Qwen3.8 / Swift-1.5 (27B)\*\* | \[`Qwen3.8/Qwen3.8-Claude-NoVision.jinja`](Qwen3.8/Qwen3.8-Claude-NoVision.jinja) (\[Guide](Qwen3.8/README.md)) | Preserves Qwen3.8/Swift-1.5 MTP `<think>\\n` formatting, strips `x-anthropic-\*` headers, sorts parallel `tool\_call\_id` responses, supports inline `<\\|think\_\*\\|>` overrides, and safely omits images on text-only runs. |



\## Why Use Custom Templates With Claude Code?



1\. \*\*Static KV Prefix Caching (`x-anthropic-\*` Stripping):\*\* Claude Code injects per-request `x-anthropic-billing-header` metadata into system messages. Stripping those lines saves \~100–250 tokens per session and prevents hash changes from invalidating `--cache-ram` prefix hits.

2\. \*\*Mid-Task Reasoning Retention (`<system-reminder>` Guard):\*\* When running with `--no-reasoning-preserve`, stock templates treat injected `<system-reminder>` user messages as new human turns and wipe the model's active `<think>` chain mid-loop. These templates ignore `<system-reminder>` boundaries so reasoning stays intact until the next real user message.

3\. \*\*`/rewind` \& Tool-Call Resilience:\*\* Gracefully handles raw-string `tool\_calls.arguments`, parallel out-of-order tool results, and extra Anthropic content blocks (`thinking`, `redacted\_thinking`, `document`, `tool\_use`, `tool\_result`) without throwing Jinja exceptions.

4\. \*\*MTP Speculative Decoding Compatibility:\*\* Keeps exact whitespace and special-token framing per architecture so built-in MTP draft heads maintain high acceptance rates.



\## Quick Start



1\. Download or clone the `.jinja` file for your model.

2\. Pass `--jinja --chat-template-file <path-to-template.jinja>` to `llama-server` (see each subfolder's `README.md` for full recommended flags).

3\. Point Claude Code to your local `llama-server` in `\~/.claude/settings.json`:



```json

{

&#x20; "env": {

&#x20;   "ANTHROPIC\_BASE\_URL": "http://localhost:9931",

&#x20;   "ANTHROPIC\_AUTH\_TOKEN": "apikey",

&#x20;   "ANTHROPIC\_MODEL": "Qwen4-35B-A3B-UD-Q4\_K\_M",

&#x20;   "CLAUDE\_CODE\_MAX\_OUTPUT\_TOKENS": "22528",

&#x20;   "CLAUDE\_AUTOCOMPACT\_PCT\_OVERRIDE": "100"

&#x20; },

&#x20; "modelSettings": {

&#x20;   "Qwen4-35B-A3B-UD-Q4\_K\_M": {

&#x20;     "autoCompactWindow": 131072

&#x20;   }

&#x20; }

}

```



