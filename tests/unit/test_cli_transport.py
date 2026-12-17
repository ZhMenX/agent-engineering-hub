"""Unit tests for backend.agents.cli_transport (mocked only, no live CLI)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.agents import cli_transport
from backend.agents.cli_transport import (
    CliTransportError,
    build_command,
    invoke,
    resolve_executable,
)


def _line(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


class FakeRun:
    def __init__(self, stdout: str = "", stderr: str = "", returncode: int = 0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode
        self.calls: list[tuple[list[str], dict]] = []

    def __call__(self, command, **kwargs):
        self.calls.append((list(command), kwargs))
        return SimpleNamespace(
            stdout=self.stdout,
            stderr=self.stderr,
            returncode=self.returncode,
        )


def _install(monkeypatch, fake: FakeRun, which_result: str = "codebuddy") -> None:
    monkeypatch.setattr(cli_transport.shutil, "which", lambda name: which_result)
    monkeypatch.setattr(cli_transport.subprocess, "run", fake)


# ---------------------------------------------------------------------------
# Command / executable resolution


def test_build_command_codebuddy_and_doubao():
    assert cli_transport.PROVIDER_MODELS == {
        "doubao": "person-deepseek-v4-1-flash-261017",
        "codebuddy": "deepseek-v4.1-flash",
    }

    codebuddy = build_command("codebuddy", "codebuddy")
    assert codebuddy == [
        "codebuddy",
        "--model",
        "deepseek-v4.1-flash",
        "-p",
        "--output-format",
        "stream-json",
        "--verbose",
        "--tools",
        "Read,Glob,Grep,Edit,Write,Bash",
        "--allowedTools",
        "Read", "Glob", "Grep", "Edit", "Write",
        "Bash(git status --short)",
        "Bash(git diff)",
        "Bash(git diff --stat)",
        "Bash(git diff --check)",
        "Bash(.venv/Scripts/python.exe -m pytest -q)",
        "--permission-mode",
        "dontAsk",
    ]
    doubao = build_command("doubao", "doubao")
    assert doubao == [
        "doubao",
        "--model",
        "person-deepseek-v4-1-flash-261017",
        "-p",
        "-",
        "--permission-mode",
        "ask_risky",
        "--output-format",
        "stream-json",
    ]
    assert "--resume" not in codebuddy
    assert "--resume" not in doubao
    assert "--effort" not in codebuddy
    assert "--effort" not in doubao

    resumed = build_command("codebuddy", "codebuddy", "abc-123_x.y")
    assert resumed[-2:] == ["--resume", "abc-123_x.y"]
    assert resumed[:-2] == codebuddy
    assert build_command("doubao", "doubao", "123")[:-2] == doubao

    for argv in (codebuddy, doubao, resumed):
        assert "--dangerously-skip-permissions" not in argv
        assert "--yolo" not in argv
        assert not {"-y", "always_allow", "bypassPermissions"}.intersection(argv)


@pytest.mark.parametrize("provider", ["codebuddy", "doubao"])
def test_build_command_auto_effort_omits_native_flag(provider):
    argv = build_command(provider, provider, effort="auto")
    assert "--effort" not in argv
    assert "auto" not in argv
    assert argv.count("--model") == 1
    assert argv[argv.index("--model") + 1] == cli_transport.PROVIDER_MODELS[provider]

    resumed = build_command(provider, provider, "session-1", effort="auto")
    assert "--effort" not in resumed
    assert resumed[-2:] == ["--resume", "session-1"]
    assert resumed.count("--model") == 1
    assert resumed[resumed.index("--model") + 1] == cli_transport.PROVIDER_MODELS[provider]


@pytest.mark.parametrize("provider", ["codebuddy", "doubao"])
@pytest.mark.parametrize("effort", ["low", "medium", "high"])
def test_build_command_effort_levels(provider, effort):
    expected_model = cli_transport.PROVIDER_MODELS[provider]
    argv = build_command(provider, provider, effort=effort)
    assert argv.count("--effort") == 1
    assert argv[argv.index("--effort") + 1] == effort
    assert argv.count("--model") == 1
    assert argv[argv.index("--model") + 1] == expected_model
    if provider == "doubao":
        assert "4" not in argv
        assert "5101" not in argv

    resumed = build_command(provider, provider, "session-1", effort=effort)
    assert resumed.count("--effort") == 1
    assert resumed[resumed.index("--effort") + 1] == effort
    assert resumed[-4:] == ["--effort", effort, "--resume", "session-1"]
    assert resumed.index("--effort") < resumed.index("--resume")
    assert resumed.count("--model") == 1
    assert resumed[resumed.index("--model") + 1] == expected_model
    if provider == "doubao":
        assert "4" not in resumed
        assert "5101" not in resumed


@pytest.mark.parametrize("provider", ["codebuddy", "doubao"])
@pytest.mark.parametrize("bad", ["max", "extreme", "", "HIGH", " auto "])
def test_invalid_effort_rejected(provider, bad):
    with pytest.raises(ValueError):
        build_command(provider, provider, effort=bad)


@pytest.mark.parametrize(
    "bad",
    [
        "--dangerously-skip-permissions",
        "-p",
        "has space",
        "abc;rm -rf",
        "abc$(whoami)",
        "abc\nnext",
        "abc\ndef",
        "session'quote",
        "a/b",
        "",
    ],
)
def test_invalid_session_ids_rejected(bad):
    if bad == "":
        assert build_command("codebuddy", "codebuddy", bad)[-2:] != ["--resume", bad]
        return
    with pytest.raises(ValueError):
        build_command("codebuddy", "codebuddy", bad)


def test_invalid_provider_rejected():
    with pytest.raises(ValueError):
        build_command("other", "other")


def test_resolve_executable_falls_back_to_windows_npm_dir(monkeypatch):
    monkeypatch.setattr(cli_transport.shutil, "which", lambda name: None)
    monkeypatch.setattr(cli_transport, "_file_exists", lambda path: path == "D:/Tools/npm-global/doubao.cmd")
    assert resolve_executable("doubao") == "D:/Tools/npm-global/doubao.cmd"


def test_resolve_executable_missing_raises(monkeypatch):
    monkeypatch.setattr(cli_transport.shutil, "which", lambda name: None)
    monkeypatch.setattr(cli_transport, "_file_exists", lambda path: False)
    with pytest.raises(CliTransportError):
        resolve_executable("codebuddy")


# ---------------------------------------------------------------------------
# Invocation / stdin / cwd


def test_invoke_pipes_utf8_prompt_and_returns_normalized_result(monkeypatch, tmp_path):
    stdout = "\n".join(
        [
            _line({"type": "system", "subtype": "init", "session_id": "old-session"}),
            _line(
                {
                    "type": "assistant",
                    "message": {
                        "id": "msg_1",
                        "role": "assistant",
                        "content": [{"type": "text", "text": "你好，世界"}],
                    },
                    "session_id": "new-session",
                }
            ),
            _line(
                {
                    "type": "result",
                    "subtype": "success",
                    "is_error": False,
                    "session_id": "new-session",
                    "result": "你好，世界",
                    "ai": 1234,
                    "modelUsage": {
                        "deepseek-v4.1-flash": {"contextWindow": 200000}
                    },
                }
            ),
        ]
    )
    fake = FakeRun(stdout=stdout)
    _install(monkeypatch, fake)

    prompt = "请处理 caffè 任务"
    result = invoke("codebuddy", tmp_path, prompt, "prev-session")

    assert result["session_id"] == "new-session"
    assert result["text"] == "你好，世界"
    assert result["used"] == 1234
    assert result["window"] == 200000
    assert result["visible_bytes"] == len(prompt.encode("utf-8")) + len("你好，世界".encode("utf-8"))
    assert set(result) == {"session_id", "text", "used", "window", "visible_bytes"}

    command, kwargs = fake.calls[0]
    assert command[0] == "codebuddy"
    assert command[command.index("--model") + 1] == "deepseek-v4.1-flash"
    assert "--effort" not in command
    assert command[-2:] == ["--resume", "prev-session"]
    assert "shell" not in kwargs or kwargs.get("shell") is False
    assert kwargs["input"] == prompt
    assert kwargs["encoding"] == "utf-8"
    assert kwargs["cwd"] == str(tmp_path)
    assert kwargs["timeout"] == cli_transport.DEFAULT_TIMEOUT_SECONDS


def test_invoke_doubao_content_result_and_missing_usage(monkeypatch, tmp_path):
    stdout = _line(
        {
            "type": "result",
            "subtype": "success",
            "session_id": "ds-1",
            "result": {"content": "最终答案"},
            "usage": {"input_tokens": 999999, "output_tokens": 12},
        }
    )
    fake = FakeRun(stdout=stdout)
    monkeypatch.setattr(cli_transport.shutil, "which", lambda name: "doubao")
    monkeypatch.setattr(cli_transport.subprocess, "run", fake)

    result = invoke("doubao", tmp_path, "hi", None)

    assert result["text"] == "最终答案"
    assert result["session_id"] == "ds-1"
    assert result["used"] is None
    assert result["window"] is None
    prefixed = "[agent协作] hi"
    assert result["visible_bytes"] == len(prefixed.encode()) + len("最终答案".encode())
    command, kwargs = fake.calls[0]
    assert command[:5] == [
        "doubao",
        "--model",
        "person-deepseek-v4-1-flash-261017",
        "-p",
        "-",
    ]
    assert command.count("--model") == 1
    assert "--effort" not in command
    assert "--resume" not in command
    assert kwargs["input"] == prefixed


@pytest.mark.parametrize(
    "provider,model,permission_mode",
    [
        ("codebuddy", "deepseek-v4.1-flash", "dontAsk"),
        ("doubao", "person-deepseek-v4-1-flash-261017", "ask_risky"),
    ],
)
def test_invoke_effort_reaches_subprocess_with_permissions_preserved(
    monkeypatch, tmp_path, provider, model, permission_mode
):
    stdout = _line(
        {
            "type": "result",
            "subtype": "success",
            "session_id": "s-effort",
            "result": "ok",
        }
    )
    fake = FakeRun(stdout=stdout)
    _install(monkeypatch, fake, which_result=provider)

    result = invoke(provider, tmp_path, "继续任务", "prev-session", effort="high")

    assert result["session_id"] == "s-effort"
    command, kwargs = fake.calls[0]
    assert command[0] == provider
    assert command[command.index("--model") + 1] == model
    assert command.count("--effort") == 1
    assert command[command.index("--effort") + 1] == "high"
    assert command.index("--effort") < command.index("--resume")
    assert command[-4:] == ["--effort", "high", "--resume", "prev-session"]
    assert kwargs["input"] == "继续任务"
    assert kwargs["encoding"] == "utf-8"
    assert kwargs["cwd"] == str(tmp_path)
    assert kwargs["timeout"] == cli_transport.DEFAULT_TIMEOUT_SECONDS
    assert "shell" not in kwargs or kwargs.get("shell") is False

    mode_index = command.index("--permission-mode")
    assert command[mode_index + 1] == permission_mode
    for forbidden in (
        "--dangerously-skip-permissions",
        "--yolo",
        "-y",
        "always_allow",
        "bypassPermissions",
    ):
        assert forbidden not in command

    if provider == "codebuddy":
        assert command[command.index("--tools") + 1] == "Read,Glob,Grep,Edit,Write,Bash"
        allowed_index = command.index("--allowedTools")
        assert command[allowed_index + 1 : mode_index] == [
            "Read",
            "Glob",
            "Grep",
            "Edit",
            "Write",
            "Bash(git status --short)",
            "Bash(git diff)",
            "Bash(git diff --stat)",
            "Bash(git diff --check)",
            "Bash(.venv/Scripts/python.exe -m pytest -q)",
        ]
    else:
        assert "-p" in command
        assert command[command.index("-p") + 1] == "-"


@pytest.mark.parametrize("provider", ["codebuddy", "doubao"])
def test_invoke_invalid_effort_raises_before_subprocess(monkeypatch, tmp_path, provider):
    fake = FakeRun()
    _install(monkeypatch, fake, which_result=provider)
    with pytest.raises(ValueError):
        invoke(provider, tmp_path, "prompt", None, effort="turbo")
    assert fake.calls == []


def test_errors_and_timeouts_keep_transport_error_contract(monkeypatch, tmp_path):
    class FailingRun:
        def __call__(self, command, **kwargs):
            raise OSError("cannot launch")

    monkeypatch.setattr(cli_transport.shutil, "which", lambda name: "codebuddy")
    monkeypatch.setattr(cli_transport.subprocess, "run", FailingRun())
    with pytest.raises(CliTransportError, match="failed to launch"):
        invoke("codebuddy", tmp_path, "p", None, effort="medium")


def test_usage_nested_context_used_and_model_window(monkeypatch, tmp_path):
    stdout = _line(
        {
            "type": "result",
            "subtype": "success",
            "session_id": "s1",
            "result": "ok",
            "modelUsage": {
                "other-model": {"contextWindow": 111},
                "deepseek-v4.1-flash": {"contextWindow": 131072},
            },
            "meta": {
                "usage": {
                    "codebuddy": {"ai": {"contextUsed": 4321}},
                    "input_tokens": 777777,
                }
            },
        }
    )
    fake = FakeRun(stdout=stdout)
    _install(monkeypatch, fake)

    result = invoke("codebuddy", tmp_path, "p", None)
    assert result["used"] == 4321
    assert result["window"] == 131072


def test_doubao_model_window_uses_exact_model_id(monkeypatch, tmp_path):
    stdout = _line(
        {
            "type": "result",
            "subtype": "success",
            "session_id": "ds-window",
            "result": "ok",
            "modelUsage": {
                "other-model": {"contextWindow": 111},
                "person-deepseek-v4-1-flash-261017": {"contextWindow": 262144},
            },
        }
    )
    fake = FakeRun(stdout=stdout)
    _install(monkeypatch, fake, which_result="doubao")

    result = invoke("doubao", tmp_path, "p", None)

    assert result["window"] == 262144
    assert result["used"] is None


def test_usage_literal_codebuddy_ai_slash_context_used_key(monkeypatch, tmp_path):
    stdout = _line(
        {
            "type": "result",
            "subtype": "success",
            "session_id": "s1",
            "result": "ok",
            "codebuddy.ai/contextUsed": 26539,
        }
    )
    _install(monkeypatch, FakeRun(stdout=stdout))
    result = invoke("codebuddy", tmp_path, "p", None)
    assert result["used"] == 26539


def test_context_used_preferred_over_ai(monkeypatch, tmp_path):
    stdout = _line(
        {
            "type": "result",
            "subtype": "success",
            "session_id": "s1",
            "result": "ok",
            "ai": 10,
            "nested": {"contextUsed": 20},
            "usage": {"input_tokens": 123456, "inputTokens": 123456},
        }
    )
    _install(monkeypatch, FakeRun(stdout=stdout))
    result = invoke("codebuddy", tmp_path, "p", None)
    assert result["used"] == 20


def test_missing_usage_returns_none_not_cumulative_input_tokens(monkeypatch, tmp_path):
    stdout = _line(
        {
            "type": "result",
            "subtype": "success",
            "session_id": "s2",
            "result": "done",
            "usage": {"input_tokens": 5000, "cache_read_input_tokens": 4000},
            "modelUsage": {"deepseek-v4.1-flash": {"inputTokens": 5000}},
        }
    )
    _install(monkeypatch, FakeRun(stdout=stdout))
    result = invoke("codebuddy", tmp_path, "p", None)
    assert result["used"] is None
    assert result["window"] is None


# ---------------------------------------------------------------------------
# Errors / timeout


def test_error_result_raises(monkeypatch, tmp_path):
    stdout = _line(
        {
            "type": "result",
            "subtype": "error_max_turns",
            "is_error": True,
            "session_id": "s",
            "result": "maximum turns reached",
        }
    )
    _install(monkeypatch, FakeRun(stdout=stdout))
    with pytest.raises(CliTransportError, match="maximum turns reached"):
        invoke("codebuddy", tmp_path, "p", None)


def test_nonzero_exit_raises(monkeypatch, tmp_path):
    stdout = _line(
        {
            "type": "result",
            "subtype": "success",
            "session_id": "s",
            "result": "ok",
        }
    )
    _install(monkeypatch, FakeRun(stdout=stdout, stderr="boom", returncode=2))
    with pytest.raises(CliTransportError, match="code 2"):
        invoke("codebuddy", tmp_path, "p", None)


def test_missing_result_event_raises(monkeypatch, tmp_path):
    stdout = _line({"type": "system", "subtype": "init"})
    _install(monkeypatch, FakeRun(stdout=stdout, stderr="noise"))
    with pytest.raises(CliTransportError, match="did not emit a result event"):
        invoke("codebuddy", tmp_path, "p", None)


def test_timeout_raises(monkeypatch, tmp_path):
    def raise_timeout(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs.get("timeout", 1))

    monkeypatch.setattr(cli_transport.shutil, "which", lambda name: "codebuddy")
    monkeypatch.setattr(cli_transport.subprocess, "run", raise_timeout)
    with pytest.raises(CliTransportError, match="timed out"):
        invoke("codebuddy", tmp_path, "p", None)


@pytest.mark.parametrize(
    "provider,expected_model",
    [
        ("doubao", "person-deepseek-v4-1-flash-261017"),
        ("codebuddy", "deepseek-v4.1-flash"),
    ],
)
@pytest.mark.parametrize("failure_kind", ["error_result", "nonzero_exit"])
def test_failure_does_not_retry_or_switch_model(
    monkeypatch, tmp_path, provider, expected_model, failure_kind
):
    if failure_kind == "error_result":
        stdout = _line(
            {
                "type": "result",
                "subtype": "error_max_turns",
                "is_error": True,
                "session_id": "s-fail",
                "result": "model unavailable",
            }
        )
        returncode = 0
    else:
        stdout = _line(
            {
                "type": "result",
                "subtype": "success",
                "session_id": "s-fail",
                "result": "ok",
            }
        )
        returncode = 2
    fake = FakeRun(stdout=stdout, stderr="boom", returncode=returncode)
    _install(monkeypatch, fake, which_result=provider)

    with pytest.raises(CliTransportError):
        invoke(provider, tmp_path, "p", None, effort="high")

    assert len(fake.calls) == 1
    command, _ = fake.calls[0]
    assert command[command.index("--model") + 1] == expected_model
    assert command.count("--model") == 1
    assert command[command.index("--effort") + 1] == "high"
    assert "--resume" not in command


def test_nonzero_exit_without_result_raises(monkeypatch, tmp_path):
    _install(monkeypatch, FakeRun(stdout="not json\n", stderr="fatal", returncode=1))
    with pytest.raises(CliTransportError):
        invoke("codebuddy", tmp_path, "p", None)


# ---------------------------------------------------------------------------
# visible_bytes: stream deltas and tool content


def test_visible_bytes_deduplicates_repeated_stream_deltas(monkeypatch, tmp_path):
    text = "Hello world"
    stdout = "\n".join(
        [
            _line({"type": "message_start", "message": {"id": "m1"}}),
            _line(
                {
                    "type": "stream_event",
                    "event": {
                        "type": "content_block_delta",
                        "index": 0,
                        "delta": {"type": "text_delta", "text": "Hello"},
                    },
                }
            ),
            _line(
                {
                    "type": "stream_event",
                    "event": {
                        "type": "content_block_delta",
                        "index": 0,
                        "delta": {"type": "text_delta", "text": "Hello world"},
                    },
                }
            ),
            # Repeated delta frames should not inflate the visible total.
            _line(
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": "Hello world"},
                }
            ),
            _line(
                {
                    "type": "assistant",
                    "message": {
                        "id": "m1",
                        "role": "assistant",
                        "content": [{"type": "text", "text": text}],
                    },
                }
            ),
            _line(
                {
                    "type": "result",
                    "subtype": "success",
                    "session_id": "s",
                    "result": text,
                }
            ),
        ]
    )
    _install(monkeypatch, FakeRun(stdout=stdout))
    result = invoke("codebuddy", tmp_path, "prompt", None)
    prefixed = "[agent协作] prompt"
    assert result["visible_bytes"] == len(prefixed.encode()) + len(text.encode())


def test_visible_bytes_counts_tool_use_and_result_once(monkeypatch, tmp_path):
    tool_input = {"path": "a.txt"}
    tool_result = "file contents"
    stdout = "\n".join(
        [
            _line(
                {
                    "type": "assistant",
                    "message": {
                        "id": "m1",
                        "role": "assistant",
                        "content": [
                            {"type": "text", "text": "Reading"},
                            {
                                "type": "tool_use",
                                "id": "tu1",
                                "name": "Read",
                                "input": tool_input,
                            },
                        ],
                    },
                }
            ),
            _line(
                {
                    "type": "user",
                    "message": {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": "tu1",
                                "content": tool_result,
                            }
                        ],
                    },
                }
            ),
            # A duplicate assistant frame for the same message id.
            _line(
                {
                    "type": "assistant",
                    "message": {
                        "id": "m1",
                        "role": "assistant",
                        "content": [{"type": "text", "text": "Reading"}],
                    },
                }
            ),
            _line(
                {
                    "type": "result",
                    "subtype": "success",
                    "session_id": "s",
                    "result": "Reading",
                }
            ),
        ]
    )
    _install(monkeypatch, FakeRun(stdout=stdout))
    result = invoke("codebuddy", tmp_path, "p", None)

    tool_bytes = len('Read{"path":"a.txt"}'.encode("utf-8"))
    expected = (
        len("[agent协作] p".encode())
        + len("Reading".encode())
        + tool_bytes
        + len(tool_result.encode())
    )
    assert result["visible_bytes"] == expected


def test_visible_bytes_falls_back_to_result_when_no_assistant_events(monkeypatch, tmp_path):
    stdout = _line(
        {
            "type": "result",
            "subtype": "success",
            "session_id": "s",
            "result": "Only result",
        }
    )
    _install(monkeypatch, FakeRun(stdout=stdout))
    result = invoke("codebuddy", tmp_path, "p", None)
    assert result["visible_bytes"] == len("[agent协作] p".encode()) + len("Only result".encode())


def test_fresh_session_prompt_prefixed_for_both_providers(monkeypatch, tmp_path):
    stdout = _line(
        {
            "type": "result",
            "subtype": "success",
            "session_id": "s",
            "result": "ok",
        }
    )
    for provider, executable in (("codebuddy", "codebuddy"), ("doubao", "doubao")):
        fake = FakeRun(stdout=stdout)
        monkeypatch.setattr(cli_transport.shutil, "which", lambda name, exe=executable: exe)
        monkeypatch.setattr(cli_transport.subprocess, "run", fake)
        result = invoke(provider, tmp_path, "hello", None)
        assert fake.calls[0][1]["input"] == "[agent协作] hello"
        assert result["visible_bytes"] == (
            len("[agent协作] hello".encode()) + len("ok".encode())
        )


def test_resumed_session_prompt_not_prefixed(monkeypatch, tmp_path):
    stdout = _line(
        {
            "type": "result",
            "subtype": "success",
            "session_id": "s",
            "result": "ok",
        }
    )
    for provider, executable in (("codebuddy", "codebuddy"), ("doubao", "doubao")):
        fake = FakeRun(stdout=stdout)
        monkeypatch.setattr(cli_transport.shutil, "which", lambda name, exe=executable: exe)
        monkeypatch.setattr(cli_transport.subprocess, "run", fake)
        result = invoke(provider, tmp_path, "hello", "prev-session")
        assert fake.calls[0][1]["input"] == "hello"
        assert result["visible_bytes"] == (
            len("hello".encode()) + len("ok".encode())
        )
