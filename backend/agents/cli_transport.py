"""Headless CLI transport shared by the Doubao and CodeBuddy adapters.

``invoke`` runs a provider CLI in headless stream-json mode, pipes the prompt
through UTF-8 stdin (never through a shell), parses the streamed JSON events
and returns a small, provider-neutral result dictionary::

    {
        "session_id": str,
        "text": str,
        "used": int | None,
        "window": int | None,
        "visible_bytes": int,
    }

The transport intentionally adds no permission-bypass flags.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections import deque
from collections.abc import Iterator
from pathlib import Path
from typing import Any

__all__ = [
    "CliTransportError",
    "DEFAULT_TIMEOUT_SECONDS",
    "EFFORT_LEVELS",
    "PROVIDER_MODELS",
    "WINDOWS_FALLBACK_DIR",
    "build_command",
    "invoke",
    "resolve_executable",
]


class CliTransportError(RuntimeError):
    """Raised when a provider CLI cannot be found, fails, or times out."""


# Internal effort contract. ``auto`` is resolved by the runner before launch;
# only low/medium/high are handed to the vendor CLI as a native flag.
EFFORT_LEVELS = ("auto", "low", "medium", "high")
_EFFORT_NATIVE: dict[str, str | None] = {
    "auto": None,
    "low": "low",
    "medium": "medium",
    "high": "high",
}

PROVIDER_MODELS: dict[str, str] = {
    # Doubao dispatches use only DeepSeek V4.1 Flash by its exact verified id.
    # A failure must surface as an error: never retry, fall back or switch models.
    "doubao": "person-deepseek-v4-1-flash-261017",
    "codebuddy": "deepseek-v4.1-flash",
}

WINDOWS_FALLBACK_DIR = "D:/Tools/npm-global"
# Exact commands only. Never approve arbitrary Python or a whole Git prefix.
CODEBUDDY_TOOLS = "Read,Glob,Grep,Edit,Write"
CODEBUDDY_COMMANDS = (
    "git status --short",
    "git diff",
    "git diff --stat",
    "git diff --check",
    ".venv/Scripts/python.exe -m pytest -q",
)
DEFAULT_TIMEOUT_SECONDS = 1800.0

_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
FRESH_SESSION_PREFIX = "[agent协作] "


def _validate_provider(provider: str) -> str:
    if not isinstance(provider, str) or provider not in PROVIDER_MODELS:
        supported = ", ".join(sorted(PROVIDER_MODELS))
        raise ValueError(f"unsupported provider {provider!r}; expected one of: {supported}")
    return provider


def _validate_effort(effort: str) -> str:
    if not isinstance(effort, str) or effort not in EFFORT_LEVELS:
        raise ValueError(
            f"unsupported effort {effort!r}; expected one of: {', '.join(EFFORT_LEVELS)}"
        )
    return effort


def _validate_session_id(session_id: str | None) -> str | None:
    """Validate an optional resume session id.

    Only opaque identifier characters are accepted so the value cannot be
    interpreted as another command-line option or inject shell syntax.
    """

    if session_id is None:
        return None
    if not isinstance(session_id, str):
        raise ValueError("session_id must be a string or None")
    if session_id == "":
        return None
    if not _SESSION_ID_RE.fullmatch(session_id):
        raise ValueError("session_id is not a valid resume identifier")
    return session_id


def build_command(
    provider: str,
    executable: str,
    session_id: str | None = None,
    *,
    effort: str = "auto",
) -> list[str]:
    """Build the argv for ``provider`` without invoking a shell."""

    provider = _validate_provider(provider)
    validated_session = _validate_session_id(session_id)
    validated_effort = _validate_effort(effort)
    model = PROVIDER_MODELS[provider]
    native_effort = _EFFORT_NATIVE[validated_effort]

    if provider == "codebuddy":
        argv = [
            executable,
            "--model",
            model,
            "-p",
            "--output-format",
            "stream-json",
            "--verbose",
            "--tools",
            CODEBUDDY_TOOLS + ",Bash",
            "--allowedTools",
            *CODEBUDDY_TOOLS.split(","),
            *(f"Bash({command})" for command in CODEBUDDY_COMMANDS),
            "--permission-mode",
            "dontAsk",
        ]
    else:
        argv = [
            executable,
            "--model",
            model,
            "-p",
            "-",
            "--permission-mode",
            "ask_risky",
            "--output-format",
            "stream-json",
        ]

    if native_effort is not None:
        argv.extend(["--effort", native_effort])

    if validated_session is not None:
        argv.extend(["--resume", validated_session])
    return argv


def _file_exists(path: str) -> bool:
    return Path(path).is_file()


def resolve_executable(provider: str) -> str:
    """Resolve the provider CLI from PATH, then the Windows npm fallback."""

    provider = _validate_provider(provider)
    found = shutil.which(provider)
    if found:
        return found

    if os.name == "nt":
        candidate = f"{WINDOWS_FALLBACK_DIR}/{provider}.cmd"
        if _file_exists(candidate):
            return candidate
        raise CliTransportError(
            f"{provider} CLI was not found on PATH or at {candidate}"
        )

    raise CliTransportError(f"{provider} CLI was not found on PATH")


def invoke(
    provider: str,
    workspace: Path,
    prompt: str,
    session_id: str | None,
    *,
    effort: str = "auto",
) -> dict[str, Any]:
    """Run one headless CLI turn and return the normalized result dictionary."""

    provider = _validate_provider(provider)
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    if workspace is None:
        raise ValueError("workspace is required")
    workspace_path = Path(workspace)
    validated_session = _validate_session_id(session_id)
    validated_effort = _validate_effort(effort)

    executable = resolve_executable(provider)
    command = build_command(provider, executable, validated_session, effort=validated_effort)
    wire_prompt = (
        prompt if validated_session is not None else FRESH_SESSION_PREFIX + prompt
    )

    try:
        completed = subprocess.run(
            command,
            input=wire_prompt,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(workspace_path),
            timeout=DEFAULT_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise CliTransportError(
            f"{provider} CLI timed out after {DEFAULT_TIMEOUT_SECONDS:g} seconds"
        ) from exc
    except OSError as exc:
        raise CliTransportError(
            f"failed to launch {provider} CLI: {exc}"
        ) from exc

    stdout = _as_text(getattr(completed, "stdout", ""))
    stderr = _as_text(getattr(completed, "stderr", ""))
    events = _parse_events(stdout)

    result_event = _find_result_event(events)
    if result_event is None:
        detail = _stream_error_detail(events) or _tail(stderr)
        message = f"{provider} CLI did not emit a result event"
        if detail:
            message += f": {detail}"
        raise CliTransportError(message)

    error_message = _result_error_message(result_event)
    if error_message is not None:
        raise CliTransportError(
            f"{provider} CLI reported an error result: {error_message}"
        )

    returncode = getattr(completed, "returncode", 0)
    if returncode not in (0, None):
        detail = _tail(stderr)
        message = f"{provider} CLI exited with code {returncode}"
        if detail:
            message += f": {detail}"
        raise CliTransportError(message)

    collector = _VisibleCollector()
    for event in events:
        collector.feed(event)

    raw_result_text = _extract_result_text(result_event)
    if raw_result_text is None:
        text = "".join(collector.assistant_texts())
    else:
        text = raw_result_text

    used = _extract_used(result_event)
    if used is None:
        for event in reversed(events):
            if event is result_event:
                continue
            used = _extract_used(event)
            if used is not None:
                break

    window = _extract_window(result_event, provider)
    if window is None:
        for event in reversed(events):
            if event is result_event:
                continue
            window = _extract_window(event, provider)
            if window is not None:
                break

    session = _extract_session_id(result_event, events, validated_session)
    visible_bytes = len(wire_prompt.encode("utf-8")) + collector.visible_content_bytes(
        raw_result_text
    )

    return {
        "session_id": session,
        "text": text,
        "used": used,
        "window": window,
        "visible_bytes": visible_bytes,
    }


# ---------------------------------------------------------------------------
# Subprocess output helpers


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _tail(text: str, limit: int = 2000) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[-limit:]


def _parse_events(stdout: str) -> list[dict[str, Any]]:
    text = stdout.lstrip("\ufeff")
    events: list[dict[str, Any]] = []

    def add_object(obj: Any) -> None:
        if isinstance(obj, dict):
            events.append(obj)
        elif isinstance(obj, list):
            events.extend(item for item in obj if isinstance(item, dict))

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        add_object(obj)

    if not events and text.strip():
        try:
            add_object(json.loads(text))
        except json.JSONDecodeError:
            pass
    return events


def _find_result_event(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    for event in reversed(events):
        etype = event.get("type")
        if isinstance(etype, str) and etype.lower() == "result":
            return event
    return None


def _result_error_message(event: dict[str, Any]) -> str | None:
    subtype = event.get("subtype")
    is_error = event.get("is_error")
    status = event.get("status")

    failed = False
    reasons: list[str] = []
    if is_error is True:
        failed = True
        reasons.append("is_error=true")
    if isinstance(subtype, str) and subtype.strip():
        if subtype.strip().lower() != "success":
            failed = True
            reasons.append(f"subtype={subtype}")
    if isinstance(status, str) and status.strip().lower() in {"error", "failed", "failure"}:
        failed = True
        reasons.append(f"status={status}")
    if event.get("error") not in (None, False, "", {}, []):
        failed = True

    if not failed:
        return None

    detail = _error_detail(event)
    if detail:
        return f"{'; '.join(reasons)}: {detail}" if reasons else detail
    return "; ".join(reasons) if reasons else "unknown error"


def _error_detail(event: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("error", "error_message", "errors", "message", "result", "content"):
        value = event.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())
        elif isinstance(value, dict):
            text = _value_to_text(value)
            if text and text.strip():
                parts.append(text.strip())
            else:
                for nested_key in ("message", "error", "detail"):
                    nested = value.get(nested_key)
                    if isinstance(nested, str) and nested.strip():
                        parts.append(nested.strip())
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str) and item.strip():
                    parts.append(item.strip())
                elif isinstance(item, dict):
                    nested = item.get("message") or item.get("text")
                    if isinstance(nested, str) and nested.strip():
                        parts.append(nested.strip())
    unique: list[str] = []
    for part in parts:
        if part not in unique:
            unique.append(part)
    return "; ".join(unique)


def _stream_error_detail(events: list[dict[str, Any]]) -> str:
    for event in reversed(events):
        etype = event.get("type")
        if isinstance(etype, str) and etype.lower() == "error":
            detail = _error_detail(event)
            if detail:
                return detail
    return ""


def _extract_result_text(event: dict[str, Any]) -> str | None:
    if "result" in event:
        text = _value_to_text(event.get("result"))
        if text is not None:
            return text
    if "content" in event:
        text = _value_to_text(event.get("content"))
        if text is not None:
            return text
    message = event.get("message")
    if isinstance(message, dict):
        text = _value_to_text(message.get("content"))
        if text is not None:
            return text
    return None


def _value_to_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                btype = item.get("type")
                if btype in (None, "text", "output_text"):
                    text = item.get("text")
                    if isinstance(text, str):
                        parts.append(text)
                    elif isinstance(item.get("content"), str):
                        parts.append(item["content"])
        return "".join(parts) if parts else None
    if isinstance(value, dict):
        btype = value.get("type")
        if btype in (None, "text", "output_text"):
            for key in ("text", "content", "result", "value"):
                nested = value.get(key)
                if isinstance(nested, str):
                    return nested
                if isinstance(nested, (dict, list)):
                    text = _value_to_text(nested)
                    if text is not None:
                        return text
    return None


def _extract_session_id(
    result_event: dict[str, Any],
    events: list[dict[str, Any]],
    fallback: str | None,
) -> str:
    value = result_event.get("session_id")
    if isinstance(value, str) and value:
        return value
    for event in reversed(events):
        candidate = event.get("session_id")
        if isinstance(candidate, str) and candidate:
            return candidate
    for mapping in _iter_dicts_breadth_first(result_event):
        for key in ("session_id", "sessionId"):
            candidate = mapping.get(key)
            if isinstance(candidate, str) and candidate:
                return candidate
    return fallback or ""


# ---------------------------------------------------------------------------
# Usage / context window extraction


def _numeric_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        if value >= 0 and value.is_integer():
            return int(value)
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.isdigit():
            return int(stripped)
    return None


def _iter_dicts_breadth_first(root: Any) -> Iterator[dict[str, Any]]:
    queue: deque[Any] = deque([root])
    seen: set[int] = set()
    while queue:
        current = queue.popleft()
        if isinstance(current, (dict, list)):
            ident = id(current)
            if ident in seen:
                continue
            seen.add(ident)
        if isinstance(current, dict):
            yield current
            for value in current.values():
                if isinstance(value, (dict, list)):
                    queue.append(value)
        elif isinstance(current, list):
            for item in current:
                if isinstance(item, (dict, list)):
                    queue.append(item)


def _lowered(mapping: dict[str, Any]) -> dict[str, Any]:
    return {str(key).lower(): value for key, value in mapping.items()}


_USED_PRIMARY_KEYS = (
    "contextused",
    "context_used",
    "context-used",
    "codebuddy.contextused",
    "codebuddy.ai/contextused",
    "ai/contextused",
    "ai.contextused",
    "ai/context_used",
)

_USED_NESTED_VALUE_KEYS = (
    "contextused",
    "context_used",
    "used",
    "value",
    "tokens",
    "count",
    "total",
)


def _used_from_primary(value: Any) -> int | None:
    direct = _numeric_int(value)
    if direct is not None:
        return direct
    if isinstance(value, (dict, list)):
        for mapping in _iter_dicts_breadth_first(value):
            lowered = _lowered(mapping)
            for key in _USED_NESTED_VALUE_KEYS:
                if key in lowered:
                    nested = _numeric_int(lowered[key])
                    if nested is not None:
                        return nested
    return None


def _used_from_ai(value: Any) -> int | None:
    direct = _numeric_int(value)
    if direct is not None:
        return direct
    if isinstance(value, (dict, list)):
        for mapping in _iter_dicts_breadth_first(value):
            lowered = _lowered(mapping)
            for key in _USED_NESTED_VALUE_KEYS:
                if key in lowered:
                    nested = _numeric_int(lowered[key])
                    if nested is not None:
                        return nested
    return None


def _extract_used(event: dict[str, Any]) -> int | None:
    # Prefer explicit context-used fields anywhere in the event (possibly
    # nested), then fall back to an ``ai`` field (numeric or nested object).
    for mapping in _iter_dicts_breadth_first(event):
        lowered = _lowered(mapping)
        for key in _USED_PRIMARY_KEYS:
            if key in lowered:
                used = _used_from_primary(lowered[key])
                if used is not None:
                    return used

    for mapping in _iter_dicts_breadth_first(event):
        lowered = _lowered(mapping)
        for key in ("ai", "codebuddy.ai"):
            if key in lowered:
                used = _used_from_ai(lowered[key])
                if used is not None:
                    return used
    return None


def _extract_window(event: dict[str, Any], provider: str) -> int | None:
    requested_model = PROVIDER_MODELS.get(provider, "")

    for mapping in _iter_dicts_breadth_first(event):
        lowered = _lowered(mapping)
        for key in ("modelusage", "model_usage"):
            value = lowered.get(key)
            if isinstance(value, dict) and value:
                window = _window_from_model_usage(value, requested_model)
                if window is not None:
                    return window

    # Fallback: a directly nested contextWindow field.
    for mapping in _iter_dicts_breadth_first(event):
        lowered = _lowered(mapping)
        for key in ("contextwindow", "context_window"):
            if key in lowered:
                window = _numeric_int(lowered[key])
                if window is not None:
                    return window
    return None


def _window_from_model_usage(
    model_usage: dict[str, Any],
    requested_model: str,
) -> int | None:
    entries = [(str(name), info) for name, info in model_usage.items()]
    ordered: list[tuple[str, Any]] = []

    if requested_model:
        requested_lower = requested_model.lower()
        for name, info in entries:
            if name.lower() == requested_lower:
                ordered.append((name, info))
        for name, info in entries:
            if name.lower() != requested_lower and requested_lower in name.lower():
                ordered.append((name, info))
    for name, info in entries:
        if all(name != existing for existing, _ in ordered):
            ordered.append((name, info))

    for _, info in ordered:
        window = _window_from_info(info)
        if window is not None:
            return window
    return None


def _window_from_info(info: Any) -> int | None:
    if not isinstance(info, (dict, list)):
        return None
    for mapping in _iter_dicts_breadth_first(info):
        lowered = _lowered(mapping)
        for key in ("contextwindow", "context_window"):
            if key in lowered:
                window = _numeric_int(lowered[key])
                if window is not None:
                    return window
    return None


# ---------------------------------------------------------------------------
# Visible-byte accounting


class _VisibleCollector:
    """Collect assistant/tool visible content, de-duplicating stream deltas."""

    def __init__(self) -> None:
        self._assistant: dict[tuple[Any, ...], str] = {}
        self._assistant_msg_ids: set[str] = set()
        self._tools: dict[tuple[Any, ...], str] = {}
        self._deltas: dict[tuple[Any, ...], str] = {}
        self._delta_epoch = 0
        self._anon = 0

    def feed(self, event: dict[str, Any]) -> None:
        etype = event.get("type")
        if isinstance(etype, str) and etype.lower() == "stream_event":
            inner = event.get("event")
            if not isinstance(inner, dict):
                inner = event.get("data")
            if isinstance(inner, dict):
                self._handle(inner, parent=event)
            return
        self._handle(event, parent=None)

    def _handle(self, event: dict[str, Any], parent: dict[str, Any] | None) -> None:
        etype = event.get("type")
        kind = etype.lower() if isinstance(etype, str) else ""

        if kind == "message_start":
            self._delta_epoch += 1
            return
        if kind in ("content_block_delta", "text_delta"):
            self._handle_delta(event, parent)
            return
        if kind == "content_block":
            block = event.get("content_block")
            if isinstance(block, dict):
                self._handle_block(
                    block,
                    self._message_id(event, parent),
                    event.get("index", 0),
                )
            return
        if kind == "assistant":
            self._handle_assistant(event, parent)
            return
        if kind == "message":
            message = event.get("message") if isinstance(event.get("message"), dict) else event
            role = message.get("role") or event.get("role")
            if role == "user":
                self._handle_tool_event(event)
            else:
                self._handle_assistant(event, parent)
            return
        if kind == "user":
            self._handle_tool_event(event)
            return
        if kind == "tool":
            self._handle_tool_event(event)
            return
        if kind == "tool_result":
            self._add_tool_result(event, 0)
            return
        if kind == "text":
            text = event.get("text")
            if not isinstance(text, str) and isinstance(event.get("content"), str):
                text = event.get("content")
            if isinstance(text, str):
                self._add_assistant_text(self._message_id(event, parent), 0, text)

    @staticmethod
    def _message_id(event: dict[str, Any], parent: dict[str, Any] | None) -> str:
        for source in (event, parent):
            if not isinstance(source, dict):
                continue
            value = source.get("message_id")
            if isinstance(value, str) and value:
                return value
            message = source.get("message")
            if isinstance(message, dict):
                msg_id = message.get("id")
                if isinstance(msg_id, str) and msg_id:
                    return msg_id
            msg_id = source.get("id")
            if isinstance(msg_id, str) and msg_id and source.get("type") == "assistant":
                return msg_id
        return ""

    def _handle_assistant(
        self,
        event: dict[str, Any],
        parent: dict[str, Any] | None,
    ) -> None:
        message = event.get("message") if isinstance(event.get("message"), dict) else event
        role = message.get("role") or event.get("role")
        if role == "user":
            self._handle_tool_event(event)
            return

        msg_id = message.get("id") if isinstance(message.get("id"), str) else ""
        if not msg_id:
            msg_id = self._message_id(event, parent)
        if msg_id:
            self._assistant_msg_ids.add(msg_id)

        content = message.get("content")
        if content is None:
            content = event.get("content")
        if content is None and isinstance(event.get("text"), str):
            content = event.get("text")

        if isinstance(content, (str, dict)):
            content = [content]
        if not isinstance(content, list):
            return

        for position, block in enumerate(content):
            if isinstance(block, str):
                self._add_assistant_text(msg_id, position, block)
            elif isinstance(block, dict):
                self._handle_block(block, msg_id, block.get("index", position))

    def _handle_block(self, block: dict[str, Any], msg_id: str, position: Any) -> None:
        btype = block.get("type")
        if btype in (None, "text", "output_text") and isinstance(block.get("text"), str):
            self._add_assistant_text(msg_id, position, block["text"])
        elif btype == "tool_use":
            self._add_tool_use(block, msg_id, position)
        elif btype == "tool_result":
            self._add_tool_result(block, position)

    def _handle_delta(
        self,
        event: dict[str, Any],
        parent: dict[str, Any] | None,
    ) -> None:
        delta = event.get("delta")
        if not isinstance(delta, dict):
            delta = event
        dtype = delta.get("type")
        if dtype not in (None, "text_delta", "text"):
            return
        text = delta.get("text")
        if not isinstance(text, str) or text == "":
            return

        msg_id = self._message_id(event, parent)
        index = event.get("index", 0)
        key = ("delta", self._delta_epoch, msg_id, index)
        current = self._deltas.get(key, "")
        if current and text.startswith(current):
            self._deltas[key] = text
        elif current and current.startswith(text):
            return
        else:
            self._deltas[key] = current + text

    def _add_assistant_text(self, msg_id: str, position: Any, text: str) -> None:
        if not isinstance(text, str) or text == "":
            return
        if msg_id:
            base: tuple[Any, ...] = ("assistant", msg_id, str(position))
        else:
            base = ("assistant", "", str(position))

        if base not in self._assistant:
            self._assistant[base] = text
            return
        existing = self._assistant[base]
        if text == existing:
            return
        if text.startswith(existing):
            self._assistant[base] = text
            return
        if existing.startswith(text):
            return
        self._anon += 1
        self._assistant[base + ("extra", self._anon)] = text

    def _add_tool_use(self, block: dict[str, Any], msg_id: str, position: Any) -> None:
        tool_id = block.get("id")
        if isinstance(tool_id, str) and tool_id:
            key: tuple[Any, ...] = ("tool_use", tool_id)
        else:
            key = ("tool_use", msg_id, str(position), str(block.get("name", "")))
        name = block.get("name") if isinstance(block.get("name"), str) else ""
        raw_input = block.get("input")
        if raw_input is None:
            payload = ""
        else:
            try:
                payload = json.dumps(
                    raw_input,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                    default=str,
                )
            except (TypeError, ValueError):
                payload = str(raw_input)
        self._put_tool(key, f"{name}{payload}")

    def _handle_tool_event(self, event: dict[str, Any]) -> None:
        message = event.get("message") if isinstance(event.get("message"), dict) else event
        content = message.get("content")
        if content is None:
            content = event.get("content")
        if isinstance(content, (str, dict)):
            content = [content]
        if isinstance(content, list):
            for position, block in enumerate(content):
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    self._add_tool_result(block, position)
                elif event.get("type") == "tool" and isinstance(block, (str, dict)):
                    text = _value_to_text(block)
                    if text:
                        self._anon += 1
                        self._put_tool(("tool", self._anon), text)
        elif event.get("type") == "tool_result":
            self._add_tool_result(event, 0)

    def _add_tool_result(self, block: dict[str, Any], position: Any) -> None:
        tool_use_id = block.get("tool_use_id") or block.get("id")
        content = block.get("content")
        text = _value_to_text(content)
        if text is None and isinstance(block.get("text"), str):
            text = block["text"]
        if not isinstance(text, str) or text == "":
            return
        if isinstance(tool_use_id, str) and tool_use_id:
            key: tuple[Any, ...] = ("tool_result", tool_use_id)
        else:
            key = ("tool_result", "anon", str(position), str(hash(text)))
        self._put_tool(key, text)

    def _put_tool(self, key: tuple[Any, ...], text: str) -> None:
        if not text:
            return
        if key not in self._tools:
            self._tools[key] = text
            return
        existing = self._tools[key]
        if text == existing or existing.startswith(text):
            return
        if text.startswith(existing):
            self._tools[key] = text
            return
        self._anon += 1
        self._tools[key + ("extra", self._anon)] = text

    def assistant_texts(self) -> list[str]:
        return list(self._assistant.values())

    def visible_content_bytes(self, result_text: str | None) -> int:
        assistant_texts = list(self._assistant.values())
        units: list[str] = list(assistant_texts)
        units.extend(self._tools.values())

        seen_deltas: set[str] = set()
        for (_, _, msg_id, _), delta_text in self._deltas.items():
            if not delta_text:
                continue
            if msg_id and msg_id in self._assistant_msg_ids:
                continue
            if any(
                delta_text == text
                or text.startswith(delta_text)
                or delta_text.startswith(text)
                for text in assistant_texts
            ):
                continue
            if (
                not assistant_texts
                and result_text is not None
                and result_text != ""
                and (
                    delta_text == result_text
                    or result_text.startswith(delta_text)
                    or delta_text.startswith(result_text)
                )
            ):
                continue
            if delta_text in seen_deltas:
                continue
            seen_deltas.add(delta_text)
            units.append(delta_text)

        if not assistant_texts and result_text:
            units.append(result_text)

        return sum(len(unit.encode("utf-8")) for unit in units)
