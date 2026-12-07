"""Slot checkpoint hook: save main-thread KV cache before subagent launches/resumes,
restore it on SubagentStop or server restart.

Assumes a single active Claude Code session per llama-server instance (--parallel 1).

Wiring (settings.json):
  pre     = PreToolUse   (Agent|Task|SendMessage)  main agent only
  post    = SubagentStop
  cleanup = SessionEnd and PreCompact
  startup = SessionStart

Layout in SAVE_DIR:
  main_<session_id>.bin     KV checkpoint
  main_<session_id>.json    sidecar: {"tokens": N, "saved_at": "..."}
  main_<session_id>.warned  marker file: emits at most once per unprotected episode, re-armed on save
"""
import datetime
import glob
import json
import os
import re
import sys
import time
import urllib.request
import shlex
import subprocess

SERVER = os.environ.get("LLAMA_SERVER_URL", "http://127.0.0.1:9931")
DEFAULT_SAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkpoints")


def detect_save_dir():
    env_dir = os.environ.get("LLAMA_SLOT_SAVE_PATH")
    if env_dir:
        return env_dir
    try:
        if os.name == "nt":
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command",
                 "(Get-CimInstance Win32_Process -Filter \"Name='llama-server.exe'\").CommandLine"],
                timeout=2, stderr=subprocess.DEVNULL, text=True
            )
            args = shlex.split(out, posix=False)
        else:
            out = subprocess.check_output(
                ["ps", "-eo", "args"], timeout=2, stderr=subprocess.DEVNULL, text=True
            )
            line = next((l for l in out.splitlines() if "llama-server" in l), "")
            args = shlex.split(line)
        for i, tok in enumerate(args):
            cleaned = tok.strip('"').strip("'")
            if cleaned == "--slot-save-path" and i + 1 < len(args):
                return args[i + 1].strip('"').strip("'")
            if cleaned.startswith("--slot-save-path="):
                return cleaned.split("=", 1)[1].strip('"').strip("'")
    except Exception:
        pass
    return DEFAULT_SAVE_DIR


SAVE_DIR = detect_save_dir()
LOG_FILE = os.path.join(SAVE_DIR, "hook.log")
MAX_LOG_BYTES = 512 * 1024
MIN_SAVE_TOKENS = 128         # skip only truly empty slots
MAX_AGE_SECONDS = 24 * 3600   # startup sweep threshold
RESET_SOURCES = {"clear", "/clear"}


def sanitize_key(raw):
    return re.sub(r"[^a-zA-Z0-9_-]", "_", raw or "default")


def log(msg):
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
        try:
            if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > MAX_LOG_BYTES:
                os.replace(LOG_FILE, LOG_FILE + ".old")
        except OSError:
            pass
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass


def warn_agent(hook_input, msg, warn_flag):
    # Informational only (no permissionDecision); strictly gated to PreToolUse
    # and deduped to at most once per unprotected episode.
    if hook_input.get("hook_event_name") not in (None, "PreToolUse"):
        return
    if os.path.exists(warn_flag):
        return
    try:
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": "slot manager: " + msg,
            }
        }), flush=True)
        os.makedirs(SAVE_DIR, exist_ok=True)
        with open(warn_flag, "w", encoding="utf-8") as f:
            f.write("1")
    except OSError:
        pass


def get_slot():
    # ?tokens=1 caps the prompt-token array to 1 element on each poll.
    with urllib.request.urlopen(f"{SERVER}/slots?tokens=1", timeout=3) as resp:
        slots = json.loads(resp.read().decode())
        return slots[0] if isinstance(slots, list) and slots else None


def main_tokens(slot):
    return slot.get("n_prompt_tokens", 0)


def wait_until_idle(max_wait=5.0):
    deadline = time.time() + max_wait
    while time.time() < deadline:
        slot = get_slot()
        if slot and not slot.get("is_processing", False):
            return slot
        time.sleep(0.15)
    return None


def post_slot_action(action, filename=None):
    url = f"{SERVER}/slots/0?action={action}"
    payload = json.dumps({"filename": filename}).encode() if filename else b""
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def try_restore(bin_name, context_label):
    try:
        body = post_slot_action("restore", bin_name)
        resp_summary = body.decode("utf-8", errors="replace").strip()[:200]
        log(f"{context_label}: restored {bin_name} (server: {resp_summary})")
    except Exception as e:
        log(f"{context_label}: restore failed: {e} — session will re-prefill")


def remove_checkpoint(bin_path, meta_path, reason, warn_flag=None):
    for path in (bin_path, meta_path, warn_flag):
        if path and os.path.exists(path):
            try:
                os.remove(path)
                log(f"{reason}: removed {path}")
            except OSError:
                pass


def load_meta(meta_path, bin_path, warn_flag, phase_label):
    try:
        with open(meta_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        remove_checkpoint(bin_path, meta_path, f"{phase_label}(corrupt_meta)", warn_flag)
        return None


def sweep_stale():
    cutoff = time.time() - MAX_AGE_SECONDS
    for path in glob.glob(os.path.join(SAVE_DIR, "main_*")):
        try:
            if os.path.getmtime(path) < cutoff:
                os.remove(path)
                log(f"startup: removed stale {path}")
        except OSError:
            pass


def main():
    if len(sys.argv) < 2:
        return
    phase = sys.argv[1]

    try:
        hook_input = json.loads(sys.stdin.read() or "{}")
    except Exception:
        hook_input = {}

    safe_session = sanitize_key(hook_input.get("session_id"))
    bin_name = f"main_{safe_session}.bin"
    bin_path = os.path.join(SAVE_DIR, bin_name)
    meta_path = os.path.join(SAVE_DIR, f"main_{safe_session}.json")
    warn_flag = os.path.join(SAVE_DIR, f"main_{safe_session}.warned")

    try:
        if phase == "pre":
            if hook_input.get("agent_id"):
                return
            slot = wait_until_idle(5.0) or get_slot()
            if not slot:
                log("pre: skipped (no slot returned)")
                return
            if slot.get("is_processing", False):
                log("pre: skipped (slot busy)")
                if not (os.path.exists(bin_path) and os.path.exists(meta_path)):
                    warn_agent(
                        hook_input,
                        "main KV checkpoint was skipped because the single server "
                        "slot was busy; avoid parallel subagents and expect a "
                        "prompt re-eval when this subagent returns.",
                        warn_flag,
                    )
                return
            tokens = main_tokens(slot)
            if tokens < MIN_SAVE_TOKENS:
                log(f"pre: skipped ({tokens} < {MIN_SAVE_TOKENS} tokens)")
                return
            if os.path.exists(meta_path) and os.path.exists(bin_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as f:
                        if json.load(f).get("tokens") == tokens:
                            log(f"pre: skipped (already saved at {tokens} tokens)")
                            return
                except Exception:
                    pass
            os.makedirs(SAVE_DIR, exist_ok=True)
            post_slot_action("save", bin_name)
            tmp_meta = f"{meta_path}.{os.getpid()}.tmp"
            with open(tmp_meta, "w", encoding="utf-8") as f:
                json.dump(
                    {"tokens": tokens, "saved_at": datetime.datetime.now().isoformat()},
                    f,
                )
            os.replace(tmp_meta, meta_path)
            if os.path.exists(warn_flag):
                try:
                    os.remove(warn_flag)
                except OSError:
                    pass
            log(f"pre: saved {bin_path} ({tokens} tokens)")

        elif phase == "post":
            if not (os.path.exists(meta_path) and os.path.exists(bin_path)):
                return
            meta = load_meta(meta_path, bin_path, warn_flag, "post")
            if meta is None:
                return
            slot = wait_until_idle(1.5) or get_slot()
            if not slot:
                log("post: skipped restore (no slot returned)")
                return
            if slot.get("is_processing", False):
                log("post: skipped restore (slot busy)")
                return
            try_restore(bin_name, f"post ({meta.get('tokens', '?')} tokens)")

        elif phase == "cleanup":
            remove_checkpoint(bin_path, meta_path, "cleanup", warn_flag)

        elif phase == "startup":
            sweep_stale()
            if hook_input.get("source") in RESET_SOURCES:
                remove_checkpoint(bin_path, meta_path, "startup(reset)", warn_flag)
                return
            if os.path.exists(meta_path) and os.path.exists(bin_path):
                meta = load_meta(meta_path, bin_path, warn_flag, "startup")
                if meta is None:
                    return
                slot = get_slot()
                if not slot:
                    log("startup: skipped restore (no slot returned)")
                    return
                if slot.get("is_processing", False):
                    log("startup: skipped restore (slot busy)")
                    return
                residency = main_tokens(slot)
                saved = meta.get("tokens", 0)
                if residency < saved:
                    try_restore(bin_name, "startup")
                else:
                    log(f"startup: kept cache (residency {residency} >= saved {saved})")

    except Exception as e:
        log(f"{phase} error: {e}")


if __name__ == "__main__":
    main()
    sys.exit(0)
