"""Context budget runner with persistent per-task sessions and rotation policy."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

PROVIDERS = ("doubao", "codebuddy")
EFFORT_LEVELS = ("auto", "low", "medium", "high")
DEFAULT_POLICY_LIMIT = 300_000
LARGE_POLICY_LIMIT = 500_000

THRESHOLD_WARN_PCT = 50
THRESHOLD_CHECKPOINT_PCT = 65
THRESHOLD_ROTATE_PCT = 75
THRESHOLD_NEVER_RESUME_PCT = 80

BASE_USAGE_TOKENS = 27_000
HANDOFF_MARKER = "<<<HANDOFF>>>"
MAX_HANDOFF_TOKENS = 5_000
# Conservative token approximation: at most 3 UTF-8 bytes per token.
MAX_HANDOFF_BYTES = MAX_HANDOFF_TOKENS * 3

REPO_ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = REPO_ROOT / "data" / "sessions"
LOCK_TIMEOUT_SECONDS = 30.0

ACTION_OK = "ok"
ACTION_WARN = "warn_reduce_rereads"
ACTION_CHECKPOINT = "checkpoint_handoff"
ACTION_ROTATE = "rotate_next_step"
ACTION_NEVER_RESUME = "rotate_never_resume"
PROJECT_LABEL = "agent协作"
PROJECT_BRIEF = (
    "[Project brief] Project: agent协作 / Agent Engineering Hub, a personal multi-agent "
    "engineering system (Python 3.12, FastAPI, SQLite). Read relevant README and "
    "backend/agents/base.py when needed. Keep task_id, run_id, session_id, and workspace "
    "separate. Codex designs and reviews; implement assigned scope only, preserve unrelated "
    "edits, report validation and blockers."
)

_ACTION_RANK = {
    ACTION_OK: 0,
    ACTION_WARN: 1,
    ACTION_CHECKPOINT: 2,
    ACTION_ROTATE: 3,
    ACTION_NEVER_RESUME: 4,
}

HANDOFF_INSTRUCTION = (
    "Always append a concise cumulative handoff after the marker "
    "<<<HANDOFF>>> covering: goals, constraints, files, decisions, tests, "
    "blockers, next. Keep the handoff <= 5000 tokens."
)
WARN_INSTRUCTION = (
    "Context usage is at or above the 50% warning: reduce rereads of files "
    "and tool output; rely on existing notes and the handoff."
)
CHECKPOINT_INSTRUCTION = (
    "Context usage reached the 65% checkpoint: consolidate goals, constraints, "
    "files, decisions, tests, blockers and next steps in the handoff."
)

_LOCKS_GUARD = threading.Lock()
_PROCESS_LOCKS: dict[str, threading.Lock] = {}


def _validate_provider(provider: str) -> str:
    if provider not in PROVIDERS:
        raise ValueError(f"unsupported provider {provider!r}; expected one of {PROVIDERS}")
    return provider


def _resolve_workspace(workspace: Path | str | None) -> Path:
    return Path(workspace if workspace is not None else Path.cwd()).expanduser().resolve()


def _normalize_task_id(task_id: Any) -> str:
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("task_id must be a non-empty string")
    return task_id


def _resolve_state_dir(state_dir: Path | str | None) -> Path:
    return Path(state_dir) if state_dir is not None else Path(STATE_DIR)


def state_key(workspace: Path | str, provider: str, task_id: str) -> str:
    resolved = _resolve_workspace(workspace)
    raw = "\0".join((os.path.normcase(str(resolved)), provider, task_id))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _state_path(state_dir: Path, key: str) -> Path:
    return state_dir / f"{key}.json"


def _thread_lock(path: Path) -> threading.Lock:
    with _LOCKS_GUARD:
        lock = _PROCESS_LOCKS.get(str(path))
        if lock is None:
            lock = threading.Lock()
            _PROCESS_LOCKS[str(path)] = lock
        return lock


@contextlib.contextmanager
def _locked(state_dir: Path, key: str) -> Iterator[None]:
    state_dir.mkdir(parents=True, exist_ok=True)
    lock_path = state_dir / f"{key}.lock"
    with _thread_lock(lock_path):
        fh = open(lock_path, "a+b")
        locked = False
        try:
            fh.seek(0, os.SEEK_END)
            if fh.tell() == 0:
                fh.write(b"\0")
                fh.flush()
            deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
            if os.name == "nt":
                import msvcrt

                while True:
                    try:
                        fh.seek(0)
                        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                        locked = True
                        break
                    except OSError as exc:
                        if time.monotonic() >= deadline:
                            raise TimeoutError(f"timed out waiting for state lock {lock_path}") from exc
                        time.sleep(0.01)
            else:
                import fcntl

                while True:
                    try:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        locked = True
                        break
                    except BlockingIOError as exc:
                        if time.monotonic() >= deadline:
                            raise TimeoutError(f"timed out waiting for state lock {lock_path}") from exc
                        time.sleep(0.01)
            yield
        finally:
            try:
                if locked:
                    fh.seek(0)
                    if os.name == "nt":
                        import msvcrt

                        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            finally:
                fh.close()


def _load_state(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"invalid state file {path}: expected a JSON object")
    return data


def _atomic_write_json(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{uuid.uuid4().hex}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def _fresh_state(workspace: Path, provider: str, task_id: str, large: bool) -> dict[str, Any]:
    return {
        "workspace": str(workspace),
        "provider": provider,
        "task_id": task_id,
        "large": bool(large),
        "session_id": None,
        "effort": "auto",
        "effort_basis": None,
        "original_goal": None,
        "handoff": None,
        "used": None,
        "window": None,
        "cumulative_visible_bytes": 0,
        "turns": 0,
        "rotations": 0,
        "updated_at": None,
    }


def _normalize_state(
    loaded: dict[str, Any] | None, workspace: Path, provider: str, task_id: str, large: bool
) -> dict[str, Any]:
    state = _fresh_state(workspace, provider, task_id, large)
    if loaded:
        state.update(loaded)
        state["workspace"] = str(workspace)
        state["provider"] = provider
        state["task_id"] = task_id
        state["large"] = bool(loaded.get("large", large))
    try:
        state["cumulative_visible_bytes"] = max(0, int(state.get("cumulative_visible_bytes") or 0))
    except (TypeError, ValueError):
        state["cumulative_visible_bytes"] = 0
    try:
        state["turns"] = max(0, int(state.get("turns") or 0))
    except (TypeError, ValueError):
        state["turns"] = 0
    try:
        state["rotations"] = max(0, int(state.get("rotations") or 0))
    except (TypeError, ValueError):
        state["rotations"] = 0
    return state


def _effective_limit(large: bool, window: int | None) -> int:
    base = LARGE_POLICY_LIMIT if large else DEFAULT_POLICY_LIMIT
    if isinstance(window, int) and not isinstance(window, bool) and window > 0:
        return min(base, window)
    return base


# Auto effort classification keys off this round's original prompt only; the
# composed project memory and the --large context-size flag must not affect it.
EFFORT_HIGH_KEYWORDS = (
    "跨模块",
    "cross-module",
    "权限",
    "permission",
    "隐私",
    "privacy",
    "迁移",
    "migration",
    "alembic",
    "历史兼容",
    "兼容",
    "regression",
    "反复失败",
    "数据口径",
    "schema",
    "状态机",
    "调度器",
    "多模块",
    "架构",
    "worktree",
    "并发",
)
EFFORT_LOW_KEYWORDS = (
    "错别字",
    "typo",
    "文案",
    "wording",
    "注释",
    "docstring",
    "局部",
    "local",
    "补漏",
    "rename",
    "格式化",
    "format",
)


def _classify_effort(prompt: str) -> tuple[str, str]:
    """Classify the requested effort from the raw prompt.

    Returns ``(level, basis)``. The basis is a human-readable explanation; the
    runner reports the requested tier only and does not claim the model's
    internal reasoning behavior.
    """

    text = (prompt or "").lower()
    for keyword in EFFORT_HIGH_KEYWORDS:
        if keyword in text:
            return "high", f"auto classified high (matched keyword {keyword!r})"
    for keyword in EFFORT_LOW_KEYWORDS:
        if keyword in text:
            return "low", f"auto classified low (matched keyword {keyword!r})"
    return "medium", "auto classified medium (default)"


def _resolve_effort(explicit: str | None, prompt: str) -> tuple[str, str]:
    if explicit is not None:
        value = explicit.strip().lower()
        if value not in EFFORT_LEVELS:
            raise ValueError(
                f"unsupported effort {explicit!r}; expected one of {EFFORT_LEVELS}"
            )
        if value == "auto":
            return _classify_effort(prompt)
        return value, f"explicit --effort={value}"
    return _classify_effort(prompt)


def _classify_tokens(tokens: int, limit: int) -> str:
    if tokens * 100 >= limit * THRESHOLD_NEVER_RESUME_PCT:
        return ACTION_NEVER_RESUME
    if tokens * 100 >= limit * THRESHOLD_ROTATE_PCT:
        return ACTION_ROTATE
    if tokens * 100 >= limit * THRESHOLD_CHECKPOINT_PCT:
        return ACTION_CHECKPOINT
    if tokens * 100 >= limit * THRESHOLD_WARN_PCT:
        return ACTION_WARN
    return ACTION_OK


def _usage_before(state: dict[str, Any]) -> tuple[int, str, str]:
    used = state.get("used")
    if isinstance(used, int) and not isinstance(used, bool) and used >= 0:
        return used, "reported", "reported by transport"
    cumulative = int(state.get("cumulative_visible_bytes") or 0)
    estimated = BASE_USAGE_TOKENS + cumulative
    label = (
        f"estimated (heuristic: {BASE_USAGE_TOKENS} base + "
        f"{cumulative} cumulative visible_bytes)"
    )
    return estimated, "estimated", label


def _truncate_utf8(text: str, max_bytes: int) -> str:
    if max_bytes <= 0:
        return ""
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    return raw[:max_bytes].decode("utf-8", errors="ignore")


def _bound_handoff(text: str) -> str:
    text = (text or "").strip()
    if len(text.encode("utf-8")) <= MAX_HANDOFF_BYTES:
        return text
    marker = "\n...[handoff truncated]...\n"
    marker_bytes = len(marker.encode("utf-8"))
    budget = max(0, MAX_HANDOFF_BYTES - marker_bytes)
    head_budget = (budget * 2) // 3
    tail_budget = budget - head_budget
    head = _truncate_utf8(text, head_budget)
    raw = text.encode("utf-8")
    tail = raw[-tail_budget:].decode("utf-8", errors="ignore") if tail_budget > 0 else ""
    return (head + marker + tail).strip()


def _extract_handoff(text: str) -> str | None:
    marker_at = text.rfind(HANDOFF_MARKER)
    if marker_at < 0:
        return None
    body = text[marker_at + len(HANDOFF_MARKER) :].strip()
    if not body:
        return None
    return _bound_handoff(body)


def _fallback_handoff(
    original_goal: str | None,
    user_prompt: str,
    response_text: str,
    previous_handoff: str | None,
) -> str:
    goal = _truncate_utf8((original_goal or user_prompt or "").strip(), 1200)
    prompt_snippet = _truncate_utf8((user_prompt or "").strip(), 800)
    response_snippet = _truncate_utf8((response_text or "").strip(), 2400)
    prior = (previous_handoff or "").strip()
    lines = [
        f"goals: {goal}",
        "constraints: preserve the original task constraints from the goal and prior handoff",
        "files: (not extracted by fallback summary)",
        "decisions: (see latest response and prior handoff)",
        "tests: (not extracted by fallback summary)",
        "blockers: (not extracted by fallback summary)",
        "next: continue from the latest response",
    ]
    if prior:
        lines.append(f"prior_handoff: {prior}")
    if prompt_snippet:
        lines.append(f"latest_prompt: {prompt_snippet}")
    if response_snippet:
        lines.append(f"latest_response: {response_snippet}")
    return _bound_handoff("\n".join(lines))


MEMORY_FILES = (
    "AGENTS.md",
    "docs/memory/PROJECT.md",
    "docs/memory/STATUS.md",
    "docs/memory/CONVENTIONS.md",
    "docs/memory/ROADMAP.md",
    "docs/decisions/README.md",
    "docs/memory/LESSONS.md",
)
MEMORY_FILE_BYTES = 2048


def _project_memory() -> str:
    """Read only curated notes. Skip oversized files instead of cutting a rule in half."""
    sections = ["<<<PROJECT_MEMORY>>>"]
    for name in MEMORY_FILES:
        path = REPO_ROOT / name
        try:
            if path.resolve(strict=True) != path or not path.is_file():
                raise ValueError("unexpected memory path")
            with path.open("rb") as stream:
                data = stream.read(MEMORY_FILE_BYTES + 1)
            if len(data) > MEMORY_FILE_BYTES:
                raise ValueError("memory note exceeds size limit")
            note = data.decode("utf-8-sig").strip()
        except (OSError, ValueError, RuntimeError):
            note = "[未加载，请核对文件路径、编码及大小]"
        sections.append(f"## {name}\n{note}")
    sections.append("<<<END_PROJECT_MEMORY>>>")
    return "\n\n".join(sections)


def _compose_prompt(
    user_prompt: str,
    action: str,
    *,
    rotated: bool,
    original_goal: str | None,
    handoff: str | None,
    include_brief: bool = False,
) -> str:
    parts: list[str] = []
    if include_brief:
        parts.append(PROJECT_BRIEF)
        parts.append(_project_memory())
    if rotated:
        parts.append(
            "<<<SESSION_ROTATION>>>\n"
            f"Original goal:\n{original_goal or ''}\n\n"
            f"Previous handoff:\n{handoff or '(none)'}\n"
            "<<<END_SESSION_ROTATION>>>"
        )
    if action == ACTION_WARN:
        parts.append(WARN_INSTRUCTION)
    elif action == ACTION_CHECKPOINT:
        parts.append(CHECKPOINT_INSTRUCTION)
    parts.append(user_prompt)
    parts.append(HANDOFF_INSTRUCTION)
    return "\n\n".join(part for part in parts if part)


def _load_invoke():
    from backend.agents import cli_transport

    return cli_transport.invoke


def _validate_transport_result(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("transport returned a non-dict result")
    required = ("session_id", "text", "used", "window", "visible_bytes")
    missing = [key for key in required if key not in raw]
    if missing:
        raise ValueError(f"transport result missing keys: {', '.join(missing)}")
    session_id = raw["session_id"]
    if not isinstance(session_id, str) or not session_id:
        raise ValueError("transport session_id must be a non-empty string")
    text = raw["text"]
    if not isinstance(text, str):
        raise ValueError("transport text must be a string")
    used = raw["used"]
    if used is not None:
        if isinstance(used, bool) or not isinstance(used, int) or used < 0:
            raise ValueError("transport used must be a non-negative int or None")
    window = raw["window"]
    if window is not None:
        if isinstance(window, bool) or not isinstance(window, int) or window < 0:
            raise ValueError("transport window must be a non-negative int or None")
    visible_bytes = raw["visible_bytes"]
    if isinstance(visible_bytes, bool) or not isinstance(visible_bytes, int) or visible_bytes < 0:
        raise ValueError("transport visible_bytes must be a non-negative int")
    return {
        "session_id": session_id,
        "text": text,
        "used": used,
        "window": window if isinstance(window, int) and window > 0 else None,
        "visible_bytes": visible_bytes,
    }


def run_task(
    provider: str,
    task_id: str,
    prompt: str,
    *,
    workspace: Path | str | None = None,
    large: bool | None = None,
    state_dir: Path | str | None = None,
    effort: str | None = None,
) -> dict[str, Any]:
    provider = _validate_provider(provider)
    task_id = _normalize_task_id(task_id)
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    resolved_effort, effort_basis = _resolve_effort(effort, prompt)
    ws = _resolve_workspace(workspace)
    sdir = _resolve_state_dir(state_dir)
    key = state_key(ws, provider, task_id)
    path = _state_path(sdir, key)

    with _locked(sdir, key):
        loaded = _load_state(path)
        resolved_large = bool((loaded or {}).get("large", False)) if large is None else bool(large)
        state = _normalize_state(loaded, ws, provider, task_id, resolved_large)
        resolved_large = state["large"] if large is None else bool(large)
        state["large"] = resolved_large
        limit = _effective_limit(resolved_large, state.get("window"))

        prior_tokens, source_kind, source_label = _usage_before(state)
        can_rotate = bool(state.get("session_id")) or int(state.get("turns") or 0) > 0
        original_goal = state.get("original_goal") or prompt
        previous_handoff = state.get("handoff")

        action = _classify_tokens(prior_tokens, limit)
        rotated = False
        outgoing = ""
        projected_tokens = prior_tokens
        projected_ratio = prior_tokens / limit
        in_repo = ws == REPO_ROOT
        for _ in range(4):
            candidate_rotated = can_rotate and (
                _ACTION_RANK[action] >= _ACTION_RANK[ACTION_ROTATE]
            )
            candidate = _compose_prompt(
                prompt,
                action,
                rotated=candidate_rotated,
                original_goal=original_goal,
                handoff=previous_handoff,
                include_brief=in_repo
                and (candidate_rotated or not state.get("session_id")),
            )
            incoming_bytes = len(candidate.encode("utf-8"))
            candidate_projected = prior_tokens + incoming_bytes
            candidate_action = _classify_tokens(max(prior_tokens, candidate_projected), limit)
            if (
                candidate_action == action
                or _ACTION_RANK[candidate_action] <= _ACTION_RANK[action]
            ):
                action = candidate_action
                rotated = candidate_rotated
                outgoing = candidate
                projected_tokens = candidate_projected
                projected_ratio = candidate_projected / limit
                break
            action = candidate_action
        else:
            candidate_rotated = can_rotate and (
                _ACTION_RANK[action] >= _ACTION_RANK[ACTION_ROTATE]
            )
            outgoing = _compose_prompt(
                prompt,
                action,
                rotated=candidate_rotated,
                original_goal=original_goal,
                handoff=previous_handoff,
                include_brief=in_repo
                and (candidate_rotated or not state.get("session_id")),
            )
            rotated = candidate_rotated
            projected_tokens = prior_tokens + len(outgoing.encode("utf-8"))
            projected_ratio = projected_tokens / limit

        # Never resume an existing session once the hard cutoff is reached.
        if _classify_tokens(prior_tokens, limit) == ACTION_NEVER_RESUME and can_rotate:
            if not rotated:
                rotated = True
                outgoing = _compose_prompt(
                    prompt,
                    action,
                    rotated=True,
                    original_goal=original_goal,
                    handoff=previous_handoff,
                    include_brief=in_repo,
                )
                projected_tokens = prior_tokens + len(outgoing.encode("utf-8"))
                projected_ratio = projected_tokens / limit

        call_session_id = None if rotated else state.get("session_id")
        invoke = _load_invoke()
        raw = invoke(provider, ws, outgoing, call_session_id, effort=resolved_effort)
        result = _validate_transport_result(raw)

        new_state = dict(state)
        new_state["workspace"] = str(ws)
        new_state["provider"] = provider
        new_state["task_id"] = task_id
        new_state["large"] = resolved_large
        new_state["effort"] = resolved_effort
        new_state["effort_basis"] = effort_basis
        new_state["original_goal"] = state.get("original_goal") or prompt
        new_state["session_id"] = result["session_id"]
        if rotated:
            new_state["rotations"] = int(state.get("rotations") or 0) + 1
            base_cumulative = 0
        else:
            base_cumulative = int(state.get("cumulative_visible_bytes") or 0)
        new_state["cumulative_visible_bytes"] = base_cumulative + result["visible_bytes"]
        new_state["used"] = result["used"]
        if result["window"] is not None:
            new_state["window"] = result["window"]
        parsed_handoff = _extract_handoff(result["text"])
        if parsed_handoff:
            new_state["handoff"] = parsed_handoff
        else:
            new_state["handoff"] = _fallback_handoff(
                new_state["original_goal"],
                prompt,
                result["text"],
                state.get("handoff"),
            )
        new_state["turns"] = int(state.get("turns") or 0) + 1
        new_state["updated_at"] = datetime.now(timezone.utc).isoformat()
        _atomic_write_json(path, new_state)

        projected_source = (
            "reported + incoming prompt bytes (conservative)"
            if source_kind == "reported"
            else f"estimated + incoming prompt bytes (heuristic: {BASE_USAGE_TOKENS} base + "
            f"{base_cumulative} cumulative visible_bytes + {len(outgoing.encode('utf-8'))} incoming bytes)"
        )
        return {
            "session_id": result["session_id"],
            "text": result["text"],
            "used": result["used"],
            "window": result["window"],
            "visible_bytes": result["visible_bytes"],
            "action": action,
            "rotated": rotated,
            "session_id_used": call_session_id,
            "usage": prior_tokens,
            "usage_limit": limit,
            "usage_ratio": prior_tokens / limit,
            "usage_source": source_kind,
            "usage_source_label": source_label,
            "projected_usage": projected_tokens,
            "projected_ratio": projected_ratio,
            "projected_source_label": projected_source,
            "effort": resolved_effort,
            "effort_basis": effort_basis,
            "handoff": new_state["handoff"],
            "state": new_state,
        }


def get_status(
    provider: str,
    task_id: str,
    *,
    workspace: Path | str | None = None,
    large: bool | None = None,
    state_dir: Path | str | None = None,
) -> dict[str, Any]:
    provider = _validate_provider(provider)
    task_id = _normalize_task_id(task_id)
    ws = _resolve_workspace(workspace)
    sdir = _resolve_state_dir(state_dir)
    key = state_key(ws, provider, task_id)
    path = _state_path(sdir, key)
    with _locked(sdir, key):
        loaded = _load_state(path)
        resolved_large = bool((loaded or {}).get("large", False)) if large is None else bool(large)
        state = _normalize_state(loaded, ws, provider, task_id, resolved_large)
        limit = _effective_limit(state["large"], state.get("window"))
        usage, source_kind, source_label = _usage_before(state)
        ratio = usage / limit
        action = _classify_tokens(usage, limit)
        return {
            "exists": loaded is not None,
            "workspace": str(ws),
            "provider": provider,
            "task_id": task_id,
            "large": state["large"],
            "session_id": state.get("session_id"),
            "effort": state.get("effort"),
            "effort_basis": state.get("effort_basis"),
            "window": state.get("window"),
            "original_goal": state.get("original_goal"),
            "handoff": state.get("handoff"),
            "used": state.get("used"),
            "cumulative_visible_bytes": state.get("cumulative_visible_bytes", 0),
            "turns": state.get("turns", 0),
            "rotations": state.get("rotations", 0),
            "usage": usage,
            "usage_limit": limit,
            "usage_ratio": ratio,
            "usage_source": source_kind,
            "usage_source_label": source_label,
            "action": action,
        }


def _format_lines(info: dict[str, Any], *, include_projected: bool) -> list[str]:
    lines = [f"project: {PROJECT_LABEL}"]
    lines.extend(
        [
            f"session_id: {info.get('session_id') or '(new)'}",
            f"usage: {info['usage_ratio'] * 100:.1f}% ({info['usage']}/{info['usage_limit']})",
            f"source: {info['usage_source_label']}",
        ]
    )
    if include_projected:
        lines.append(
            f"projected: {info['projected_ratio'] * 100:.1f}% "
            f"({info['projected_usage']}/{info['usage_limit']})"
        )
        lines.append(f"projected_source: {info['projected_source_label']}")
    lines.append(f"action: {info['action']}")
    if info.get("effort"):
        basis = info.get("effort_basis") or ""
        lines.append(f"effort: {info['effort']}" + (f" ({basis})" if basis else ""))
    if "rotated" in info:
        lines.append(f"rotated: {str(bool(info['rotated'])).lower()}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m backend.agents.context_runner",
        description="Run a provider task with context budget persistence and rotation.",
    )
    parser.add_argument("provider", choices=PROVIDERS)
    parser.add_argument("task_id")
    parser.add_argument("prompt", nargs="?")
    parser.add_argument("--workspace", default=None)
    parser.add_argument("--large", action="store_true", default=None)
    parser.add_argument("--effort", choices=EFFORT_LEVELS, default="auto")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args(argv)

    workspace = _resolve_workspace(args.workspace)
    try:
        if args.status:
            if args.prompt is not None:
                parser.error("prompt must not be provided with --status")
            info = get_status(
                args.provider,
                args.task_id,
                workspace=workspace,
                large=args.large,
            )
            print("\n".join(_format_lines(info, include_projected=False)))
            if info["exists"]:
                print(f"turns: {info['turns']} rotations: {info['rotations']}")
            else:
                print("state: missing (fresh task)")
            return 0

        if args.prompt is None:
            parser.error("prompt is required unless --status is used")
        result = run_task(
            args.provider,
            args.task_id,
            args.prompt,
            workspace=workspace,
            large=args.large,
            effort=args.effort,
        )
        print(result["text"])
        print()
        print("before metrics (pre-call):")
        print("\n".join(_format_lines(result, include_projected=True)))
        info = get_status(args.provider, args.task_id, workspace=workspace)
        print()
        print("current usage (from status):")
        print("\n".join(_format_lines(info, include_projected=False)))
        if info["exists"]:
            print(f"turns: {info['turns']} rotations: {info['rotations']}")
        print(f"next_action: {info['action']}")
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI error boundary
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
