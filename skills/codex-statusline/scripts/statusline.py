"""Rodapé de uso do Codex CLI, via MCP stdio."""

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from functools import lru_cache
from math import ceil, isfinite
from pathlib import Path
from uuid import UUID


SERVER = "codex-uso"
URI = f"ui://{SERVER}/footer"
STATE_KEY = "com.openai/codex-statusline-state"
CODEX_HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
BAR_WIDTH = 5
METRIC_GAP = 1
HEADER_SEPARATOR = " · "
MUTED = "status-metadata"
USAGE_COLORS = ("green", "yellow", "red")
# Reference window for the local estimate. The MCP snapshot has no cache TTL.
CACHE_REFERENCE_MINUTES = 30
CACHE_TAIL_BYTES = 256 * 1024
TOOL = {
    "name": "statusline",
    "title": "Uso do Codex",
    "description": "Mostra modelo, pasta, branch, sessão, contexto, limites e cache.",
    "inputSchema": {"type": "object", "properties": {}},
    "_meta": {
        "openai/ui": {"entrypoints": [{"type": "statusline", "resourceUri": URI}]}
    },
}
session_starts = {}
session_rollouts = {}


def session_start(thread_id, now):
    if thread_id is None:
        return None
    started, retry_at = session_starts.get(thread_id, (None, 0))
    if thread_id in session_rollouts or now < retry_at:
        return started

    try:
        identifier = UUID(thread_id)
        thread_uuid = str(identifier)
    except (ValueError, TypeError, AttributeError):
        session_starts[thread_id] = (None, float("inf"))
        return None

    # Recent rollouts live under YYYY/MM/DD. Search from newest to oldest.
    sessions = CODEX_HOME / "sessions"
    for year in sorted(sessions.glob("[0-9][0-9][0-9][0-9]"), reverse=True):
        for month in sorted(year.glob("[0-9][0-9]"), reverse=True):
            for day in sorted(month.glob("[0-9][0-9]"), reverse=True):
                for path in day.glob(f"rollout-*-{thread_uuid}.jsonl"):
                    try:
                        with path.open("rb") as rollout:
                            entry = json.loads(rollout.readline(128 * 1024))
                        payload = entry["payload"]
                        if entry["type"] != "session_meta" or payload["id"] != thread_uuid:
                            continue
                        started = datetime.fromisoformat(
                            payload["timestamp"].replace("Z", "+00:00")
                        ).timestamp()
                    except (OSError, ValueError, KeyError, AttributeError, TypeError):
                        continue
                    session_starts[thread_id] = (started, 0)
                    session_rollouts[thread_id] = path
                    return started

    # Codex can provide a version 7 thread ID before the first rollout is saved.
    started = (identifier.int >> 80) / 1000 if identifier.version == 7 else None
    session_starts[thread_id] = (started, now + 30)
    return started


def duration(seconds):
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    if days:
        return f"{days}d{hours:02d}h"
    if hours:
        return f"{hours}h{minutes:02d}m"
    if minutes:
        return f"{minutes}m"
    return f"{seconds}s"


def styled(value, color, bold=False):
    props = {"color": color}
    if bold:
        props["weight"] = "bold"
    return {"type": "text", "props": props, "children": [value]}


def usage_segment(label, percent, status="sem dados", detail=None):
    children = [f"{label} "]
    if percent is None or not isfinite(percent):
        children.append(styled(status, MUTED))
    else:
        # Truncate the label so it agrees with the 70% and 90% color thresholds.
        shown = max(0, int(percent))
        color = USAGE_COLORS[2 if shown >= 90 else 1 if shown >= 70 else 0]
        filled = int(min(100, max(0, percent)) * BAR_WIDTH / 100 + 0.5)
        if filled:
            children.append(styled("█" * filled, color))
        if filled < BAR_WIDTH:
            children.append(styled("░" * (BAR_WIDTH - filled), MUTED))
        children.append(styled(f" {shown}%", color, bold=True))
    if detail:
        children.append(styled(f" {detail}", MUTED))
    return {"type": "text", "children": children}


def compact_tokens(tokens):
    for scale, suffix in ((1_000_000_000, "G"), (1_000_000, "M"), (1_000, "k")):
        if tokens >= scale:
            amount = f"{tokens / scale:.1f}".removesuffix(".0").replace(".", ",")
            return f"{amount}{suffix}"
    return str(tokens)


@lru_cache(maxsize=32)
def git_branch(cwd, refresh_bucket):
    # Recheck every five seconds or when the displayed workspace changes.
    try:
        result = subprocess.run(
            ["git", "-C", cwd, "symbolic-ref", "--quiet", "--short", "HEAD"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=0.4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def latest_cache_activity(path):
    if path is None:
        return None
    try:
        stat = path.stat()
        return read_cache_activity(path, stat.st_size, stat.st_mtime_ns)
    except OSError:
        return None


@lru_cache(maxsize=32)
def read_cache_activity(path, size, modified_ns):
    # Bound work on long threads and reuse the result until the rollout changes.
    start = max(0, size - CACHE_TAIL_BYTES)
    with path.open("rb") as rollout:
        rollout.seek(start)
        tail = rollout.read(size - start)
    lines = tail.split(b"\n")
    if start:
        lines = lines[1:]
    for line in reversed(lines):
        if b'"token_count"' not in line:
            continue
        try:
            entry = json.loads(line)
            payload = entry.get("payload") or {}
            if entry.get("type") != "event_msg" or payload.get("type") != "token_count":
                continue
            usage = (payload.get("info") or {}).get("last_token_usage") or {}
            if (usage.get("cached_input_tokens") or 0) > 0 or usage.get("cache_write_input_tokens"):
                return datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")).timestamp()
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return None


def cache_segment(activity, now):
    children = ["cache "]
    if activity is None or activity > now:
        children.append(styled("sem estimativa", MUTED))
    else:
        window = CACHE_REFERENCE_MINUTES * 60
        left = max(0, window - (now - activity))
        color = USAGE_COLORS[0 if left > window * 0.2 else 1 if left else 2]
        children.append(styled(f"~{ceil(left / 60)}m", color, bold=True))
        children.append(styled(f" de {CACHE_REFERENCE_MINUTES}m", MUTED))
    return {"type": "text", "children": children}

def account_windows(account):
    limits = account.get("rate_limits") or []
    shared = next((limit for limit in limits if limit.get("limit_id") == "codex"), None)
    if shared is None and len(limits) == 1:
        shared = limits[0]
    if shared is None:
        return {}
    return {
        window["window_minutes"]: window
        for key in ("primary_limit", "secondary_limit")
        if (window := shared.get(key)) and window.get("window_minutes") in (300, 10080)
    }


def render(state, now=None):
    now = time.time() if now is None else now
    thread = state.get("thread") or {}
    model = (thread.get("model") or {}).get("display_name") or "Codex"
    cwd = (thread.get("workspace") or {}).get("cwd")
    started = session_start(thread.get("id"), now)
    identity = [styled(model, "status-model", bold=True)]
    if cwd:
        folder = Path(cwd)
        identity.extend([styled(HEADER_SEPARATOR, MUTED), folder.name or str(folder)])
        branch = git_branch(cwd, int(now // 5))
        if branch:
            identity.extend([styled(HEADER_SEPARATOR, MUTED), styled(branch, "status-branch")])
    session = duration(now - started) if started is not None else "sem dados"
    identity.append(styled(f"{HEADER_SEPARATOR}Sessão {session}", MUTED))

    usage = thread.get("usage") or {}
    context = usage.get("context") or {}
    percent = context.get("used_percentage")
    used, capacity = context.get("used_tokens"), context.get("context_window_size")
    context_tokens = None
    if used is not None and capacity:
        context_tokens = f"{compact_tokens(used)}/{compact_tokens(capacity)}"
        if percent is None:
            percent = 100 * used / capacity
    segments = [usage_segment("ctx", percent, detail=context_tokens)]
    windows = account_windows(state.get("account") or {})
    for minutes, label in ((300, "5h"), (10080, "7d")):
        window = windows.get(minutes, {})
        reset = window.get("resets_at")
        if reset and reset <= now:
            segments.append(usage_segment(label, None, status="atualizando"))
            continue
        countdown = f"em {duration(reset - now)}" if reset else None
        segments.append(usage_segment(label, window.get("used_percent"), detail=countdown))

    activity = latest_cache_activity(session_rollouts.get(thread.get("id")))

    # This TUI renders the custom footer on one line. Keep the meters ahead
    # of the identity and supporting details so they survive truncation.
    return {
        "type": "row",
        "props": {"gap": METRIC_GAP, "rowGap": 0, "wrap": "wrap"},
        "children": [
            *segments,
            cache_segment(activity, now),
            {"type": "text", "children": identity},
        ],
    }

def respond(method, params):
    if method == "initialize":
        return {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": SERVER, "version": "1.0"},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method == "tools/call" and params.get("name") == TOOL["name"]:
        return {"content": [{"type": "text", "text": f"Rodapé em {URI}"}]}
    if method == "resources/list":
        return {"resources": [{"name": "footer", "uri": URI, "mimeType": "application/json"}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != URI:
            raise ValueError("Unknown resource URI")
        state = params.get("_meta", {}).get(STATE_KEY, {})
        return {"contents": [{
            "uri": URI,
            "mimeType": "application/json",
            "text": json.dumps(render(state), ensure_ascii=False),
        }]}
    raise KeyError(method)


def main():
    for line in sys.stdin.buffer:
        reply = {"jsonrpc": "2.0", "id": None}
        try:
            request = json.loads(line)
            if not isinstance(request, dict) or not isinstance(request.get("method"), str):
                reply["error"] = {"code": -32600, "message": "Invalid request"}
            elif "id" not in request:
                continue
            else:
                reply["id"] = request["id"]
                reply["result"] = respond(request["method"], request.get("params", {}))
        except json.JSONDecodeError:
            reply["error"] = {"code": -32700, "message": "Parse error"}
        except KeyError:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        except (TypeError, ValueError, AttributeError):
            reply["error"] = {"code": -32602, "message": "Invalid parameters"}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
