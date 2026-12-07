#!/usr/bin/env python
"""PreToolUse guard for Read + PostToolUse Write tracker + SessionStart/PreCompact reset.

Behavior:
  - Size & type gate (PreToolUse Read, unsliced):
      * Images: exempt from size/line caps (count toward once-per-agent budget).
      * Binary (NUL byte in first 4KB): denied even if sliced; instruct script use.
      * PDF >24KB: denied; instruct agent to pass `pages` (e.g. "1-5").
      * Text >450 lines or >24KB: denied with exact line count; instruct `offset`/`limit`.
  - Duplicate budget (PreToolUse Read & PostToolUse Write):
      * Each file can be whole-read once per agent per 12h budget window
        (`BUDGET_TTL_SECONDS`). Successful `Write` calls also record the file
        (`via="write"`) since its contents are already in context.
      * Unchanged re-reads (matching size + head/tail 1MB blake2b hash) are
        denied with disk mtime + age proof so the model does not stat/slice
        to double-check freshness. Re-reads after disk modification, with
        `offset`/`limit`/`pages`, or `allow_large: true` pass and refresh state.
      * Subagents (`agent_id`) track separate state files from the parent.
  - Lifecycle & telemetry:
      * Resets session + subagent state on `PreCompact` or `SessionStart`
        (`compact`, `clear`, `/clear`).
      * Sweeps state files >365 days old, `.lock` files >24h, and `.tmp` >1h.
      * Run `python read_guard.py --stats` to summarize audit log metrics.

Fail-open: any I/O error, bad payload, or lock timeout allows the tool call
without updating state.
State: .claude/hooks/state/<session_id>[_<agent_id>].json
       {"created_at": float, "reads": [{"path", "size", "hash", "ts"[, "via"]}]}
"""
from collections import Counter
from contextlib import contextmanager
import datetime
import hashlib
import json
import os
import re
import sys
import time

MAX_WHOLE_LINES = 450
MAX_LINE_SCAN = 5000          # report exact lines up to 5k; cap scan on huge logs
MAX_WHOLE_BYTES = 24 * 1024
MAX_HASH_BYTES = 1024 * 1024  # cap hashing (512KB head + 512KB tail) on huge files
BINARY_PROBE_BYTES = 4096
BUDGET_TTL_SECONDS = 12 * 3600
MAX_STATE_ENTRIES = 1000
STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state")
LOG_FILE = os.path.join(STATE_DIR, "guard.jsonl")
MAX_LOG_BYTES = 512 * 1024
STALE_MAX_AGE_DAYS = 365
RESET_SOURCES = {"compact", "clear", "/clear"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".tiff"}


def sanitize_key(raw_key):
    return re.sub(r"[^a-zA-Z0-9_-]", "_", raw_key)


def format_age(seconds):
    s = max(0, int(seconds))
    if s < 60:
        return f"{s}s ago"
    if s < 3600:
        return f"{s // 60}m ago"
    return f"{s // 3600}h{(s % 3600) // 60}m ago"


def format_size(num_bytes):
    if num_bytes < 1024:
        return f"{num_bytes}B"
    return f"{num_bytes / 1024:.1f}KB"


def audit_log(action, path=None, session=None, agent_id=None, **extra):
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        try:
            if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > MAX_LOG_BYTES:
                os.replace(LOG_FILE, LOG_FILE + ".old")
        except OSError:
            pass
        rec = {
            "ts": round(time.time(), 2),
            "action": action,
            "session": session or "-",
            "agent": agent_id or "main",
        }
        if path:
            rec["file"] = os.path.basename(path)
        rec.update(extra)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except Exception:
        pass


@contextmanager
def state_lock(lock_path, timeout=0.25):
    """Advisory file lock with a short timeout; yields False on contention."""
    os.makedirs(STATE_DIR, exist_ok=True)
    fd = None
    acquired = False
    deadline = time.time() + timeout
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR)
        while time.time() < deadline:
            try:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except OSError:
                time.sleep(0.01)
        yield acquired
    finally:
        if fd is not None:
            if acquired:
                try:
                    if os.name == "nt":
                        import msvcrt
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:
                    pass
            os.close(fd)


def deny(reason):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "read guard: " + reason,
        }
    }))
    sys.exit(0)


def inspect_file(path, check_lines=True):
    """Classify path as 'image', 'pdf', 'binary', 'big', or 'ok' with (size, count)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXTS:
        return "image", 0, 0
    try:
        size = os.path.getsize(path)
    except OSError:
        return "ok", 0, 0
    if ext == ".pdf":
        if not check_lines or size <= MAX_WHOLE_BYTES:
            return "ok", size, 0
        try:
            with open(path, "rb") as fb:
                raw = fb.read(MAX_HASH_BYTES)
            pages = len(re.findall(rb"/Type\s*/Page\b(?!s)", raw))
        except OSError:
            pages = 0
        return "pdf", size, pages
    try:
        with open(path, "rb") as fb:
            head = fb.read(BINARY_PROBE_BYTES)
        if b"\x00" in head:
            return "binary", size, 0
    except OSError:
        return "ok", size, 0
    if not check_lines:
        return "ok", size, 0
    lines = 0
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for lines, _ in enumerate(f, 1):
                if lines > MAX_LINE_SCAN:
                    break
    except OSError:
        return "ok", size, 0
    if size > MAX_WHOLE_BYTES or lines > MAX_WHOLE_LINES:
        return "big", size, lines
    return "ok", size, lines


def load_state(path, now):
    """Return (reads, created_at), resetting if expired or legacy-formatted."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return [], now
    if not isinstance(data, dict):
        return [], now
    created_at = data.get("created_at")
    reads = data.get("reads")
    if not isinstance(created_at, (int, float)) or not isinstance(reads, list):
        return [], now
    if now - created_at > BUDGET_TTL_SECONDS:
        return [], now
    if reads and not all(isinstance(v, dict) and "hash" in v for v in reads):
        return [], now
    return reads, created_at


def file_fingerprint(path):
    """Return (size, mtime, blake2b_hex) over size + head/tail 512KB, or (None, None, None)."""
    try:
        st = os.stat(path)
        size, mtime = st.st_size, st.st_mtime
        h = hashlib.blake2b(digest_size=16)
        h.update(str(size).encode("ascii"))
        half = MAX_HASH_BYTES // 2
        with open(path, "rb") as f:
            if size <= MAX_HASH_BYTES:
                h.update(f.read(MAX_HASH_BYTES))
            else:
                h.update(f.read(half))
                f.seek(-half, os.SEEK_END)
                h.update(f.read(half))
        return size, mtime, h.hexdigest()
    except OSError:
        return None, None, None


def save_state(path, reads, created_at):
    tmp_path = None
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        if len(reads) > MAX_STATE_ENTRIES:
            reads = reads[-MAX_STATE_ENTRIES:]
        tmp_path = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump({"created_at": created_at, "reads": reads}, f)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def state_file_for(session, agent_id=None):
    safe_session = sanitize_key(session)
    key = safe_session + ("_" + sanitize_key(agent_id) if agent_id else "")
    return os.path.join(STATE_DIR, key + ".json")


def cleanup_stale(now, active_session=None):
    safe_active = sanitize_key(active_session) if active_session else None
    try:
        for name in os.listdir(STATE_DIR):
            if name.startswith("guard.jsonl"):
                continue
            if safe_active and (name == safe_active + ".json"
                                or name.startswith(safe_active + "_")):
                continue
            p = os.path.join(STATE_DIR, name)
            age = now - os.path.getmtime(p)
            if name.endswith(".tmp") and age > 3600:
                os.remove(p)
            elif name.endswith(".lock") and age > 86400:
                os.remove(p)
            elif age > STALE_MAX_AGE_DAYS * 86400:
                os.remove(p)
    except Exception:
        pass


def print_stats():
    counts = Counter()
    saved_bytes = 0
    files = Counter()
    for p in (LOG_FILE + ".old", LOG_FILE):
        if not os.path.exists(p):
            continue
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                act = rec.get("action", "unknown")
                counts[act] += 1
                if act.startswith("deny_"):
                    saved_bytes += rec.get("size", 0)
                    if rec.get("file"):
                        files[rec["file"]] += 1
    print("ReadGuard Telemetry:")
    for act, n in counts.most_common():
        print(f"  {act:<16} {n}")
    print(f"  est_bytes_saved  {format_size(saved_bytes)} (~{saved_bytes // 4:,} tokens)")
    if files:
        print("Top denied files:")
        for fname, n in files.most_common(10):
            print(f"  {fname:<30} {n}")


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if not isinstance(data, dict):
        return

    now = time.time()
    event = data.get("hook_event_name")

    if event in ("SessionStart", "PreCompact"):
        session = data.get("session_id")
        if event == "SessionStart":
            cleanup_stale(now, active_session=session)
        if event == "PreCompact" or data.get("source") in RESET_SOURCES:
            if not session:
                return
            safe_session = sanitize_key(session)
            try:
                for name in os.listdir(STATE_DIR):
                    if not (name == safe_session + ".json"
                            or name.startswith(safe_session + "_")):
                        continue
                    os.remove(os.path.join(STATE_DIR, name))
            except OSError:
                pass
            audit_log("reset", session=session, reason=event)
        return

    if event == "PostToolUse" and data.get("tool_name") == "Write":
        resp = data.get("tool_response")
        if isinstance(resp, dict) and (resp.get("is_error") or resp.get("error")):
            return
        if isinstance(resp, str) and resp.lower().startswith("error"):
            return
        tool_input = data.get("tool_input") or {}
        raw = tool_input.get("file_path")
        session = data.get("session_id")
        agent_id = data.get("agent_id")
        if raw and session:
            path = os.path.normcase(os.path.normpath(os.path.abspath(raw)))
            size, mtime, digest = file_fingerprint(path)
            if digest is None or abs(now - mtime) > 10:
                return
            sf = state_file_for(session, agent_id)
            with state_lock(sf + ".lock") as acquired:
                if not acquired:
                    return
                reads, created_at = load_state(sf, now)
                reads = [r for r in reads if r.get("path") != path]
                reads.append({"path": path, "size": size, "hash": digest,
                              "ts": now, "via": "write"})
                save_state(sf, reads, created_at)
            audit_log("write_track", path, session, agent_id, size=size)
        return

    if event != "PreToolUse" or data.get("tool_name") != "Read":
        return

    tool_input = data.get("tool_input") or {}
    raw = tool_input.get("file_path")
    if not raw:
        return
    path = os.path.normcase(os.path.normpath(os.path.abspath(raw)))
    ext = os.path.splitext(path)[1].lower()
    session = data.get("session_id")
    agent_id = data.get("agent_id")
    allow_large = bool(tool_input.get("allow_large"))

    sliced = (tool_input.get("offset") is not None
              or tool_input.get("limit") is not None
              or tool_input.get("pages") is not None)
    kind, size, count = inspect_file(path, check_lines=not sliced)

    # Binary files can never be meaningfully read with Read (even sliced).
    if not allow_large and kind == "binary":
        audit_log("deny_binary", path, session, agent_id, size=size)
        deny(
            "%s is a binary file (%s, NUL bytes detected) and cannot be "
            "read with Read even with offset/limit. Inspect it via a Python "
            "script or dedicated tool instead."
            % (os.path.basename(path), format_size(size))
        )

    # Sliced reads always pass for text/PDF/images.
    if sliced:
        return

    if not allow_large:
        if kind == "pdf":
            audit_log("deny_pdf", path, session, agent_id, size=size)
            page_hint = f"~{count} pages, " if count else ""
            deny(
                "%s is %s%s (>%dKB). Read it in page ranges (e.g. pages: \"1-5\") "
                "instead of whole, or pass allow_large: true if you genuinely "
                "need the entire PDF."
                % (os.path.basename(path), page_hint, format_size(size),
                   MAX_WHOLE_BYTES // 1024)
            )
        if kind == "big":
            audit_log("deny_big", path, session, agent_id, size=size)
            line_str = f">{MAX_LINE_SCAN:,} lines" if count > MAX_LINE_SCAN else f"{count} lines"
            deny(
                "%s is %s (%s; limit is %dL / %dKB). Read it in slices "
                "(offset/limit, 200-250 lines) instead of whole, or pass "
                "allow_large: true if you genuinely need the entire file."
                % (os.path.basename(path), line_str, format_size(size),
                   MAX_WHOLE_LINES, MAX_WHOLE_BYTES // 1024)
            )

    if not session:
        return

    size, mtime, digest = file_fingerprint(path)
    if digest is None:
        return  # let Read surface native file-not-found / permission errors

    state_file = state_file_for(session, agent_id)
    with state_lock(state_file + ".lock") as acquired:
        if not acquired:
            return
        whole_reads, created_at = load_state(state_file, now)
        unchanged = None
        for entry in whole_reads:
            if entry.get("path") == path:
                unchanged = entry
                break
        if unchanged is not None:
            if not allow_large and [size, digest] == [unchanged.get("size"), unchanged.get("hash")]:
                mtime_str = datetime.datetime.fromtimestamp(mtime).strftime("%H:%M:%S")
                age_str = format_age(now - unchanged.get("ts", created_at))
                fname = os.path.basename(path)
                sz_str = format_size(size)
                audit_log("deny_dup", path, session, agent_id, size=size,
                          via=unchanged.get("via", "read"))
                if unchanged.get("via") == "write":
                    deny(
                        "%s (%s, mtime %s) is byte-for-byte unchanged (verified "
                        "via content hash) since you wrote it %s. Do NOT stat or "
                        "re-read it to check freshness — its full contents are "
                        "already in your context (use offset/limit only for a "
                        "specific section)." % (fname, sz_str, mtime_str, age_str)
                    )
                if ext in IMAGE_EXTS:
                    deny(
                        "%s (%s, mtime %s) is byte-for-byte unchanged (verified "
                        "via content hash) since you read it %s. Images cannot be "
                        "sliced; pass allow_large: true only if you genuinely need "
                        "to see it again." % (fname, sz_str, mtime_str, age_str)
                    )
                deny(
                    "%s (%s, mtime %s) is byte-for-byte unchanged (verified "
                    "via content hash) since you read it %s. Do NOT stat or "
                    "re-read it to check freshness — use the copy already in "
                    "your context (or offset/limit only for a specific section)."
                    % (fname, sz_str, mtime_str, age_str)
                )
            if [size, digest] != [unchanged.get("size"), unchanged.get("hash")]:
                audit_log("allow_dirty", path, session, agent_id,
                          old_size=unchanged.get("size"), new_size=size)
            elif allow_large:
                audit_log("allow_override", path, session, agent_id, size=size)
            whole_reads.remove(unchanged)
            entry = {"path": path, "size": size, "hash": digest, "ts": now}
            if allow_large:
                entry["via"] = "override"
            whole_reads.append(entry)
            save_state(state_file, whole_reads, created_at)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--stats":
        print_stats()
        sys.exit(0)
    try:
        main()
    except Exception:
        pass  # fail-open: no output, hook allows
