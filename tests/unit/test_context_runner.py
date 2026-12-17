import json
import sys
import threading
import time
from types import ModuleType, SimpleNamespace
from pathlib import Path

import pytest

import backend.agents as agents_pkg
from backend.agents import context_runner as cr


def make_result(
    session_id="s1",
    text="ok",
    used=1000,
    window=300000,
    visible_bytes=100,
):
    return {
        "session_id": session_id,
        "text": text,
        "used": used,
        "window": window,
        "visible_bytes": visible_bytes,
    }


class FakeTransport:
    def __init__(self):
        self.calls = []
        self.results = []
        self.fn = None
        self._lock = threading.Lock()

    def set_results(self, *items):
        self.fn = None
        self.results = list(items)

    def set_fn(self, fn):
        self.results = []
        self.fn = fn

    def invoke(self, provider, workspace, prompt, session_id, effort="auto", **kwargs):
        with self._lock:
            self.calls.append(
                {
                    "provider": provider,
                    "workspace": Path(workspace),
                    "prompt": prompt,
                    "session_id": session_id,
                    "effort": effort,
                    "extra_kwargs": kwargs,
                }
            )
            seq = len(self.calls)
        if self.fn is not None:
            return self.fn(provider, workspace, prompt, session_id, seq)
        if self.results:
            item = self.results.pop(0)
        else:
            item = make_result(session_id=session_id or "s1")
        if isinstance(item, BaseException):
            raise item
        if callable(item):
            return item(provider, workspace, prompt, session_id)
        return dict(item)


@pytest.fixture
def transport(monkeypatch):
    fake = FakeTransport()
    module = ModuleType("backend.agents.cli_transport")
    module.invoke = fake.invoke
    monkeypatch.setitem(sys.modules, "backend.agents.cli_transport", module)
    monkeypatch.setattr(agents_pkg, "cli_transport", module, raising=False)
    return fake


def test_thresholds_rotation_reset_and_handoff(transport, tmp_path):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    transport.set_results(
        make_result("s1", used=150000, text="one", visible_bytes=100),
        make_result("s1", used=195000, text="two", visible_bytes=100),
        make_result(
            "s1",
            used=225000,
            text="three\n<<<HANDOFF>>>\ngoals: ship\nfiles: a.py",
            visible_bytes=100,
        ),
        make_result(
            "s2",
            used=100,
            text="four\n<<<HANDOFF>>>\ngoals: ship-2",
            visible_bytes=50,
        ),
        make_result("s2", used=200, text="five", visible_bytes=50),
    )

    r1 = cr.run_task(
        "doubao", "task", "goal alpha", workspace=ws, state_dir=state_dir
    )
    assert r1["action"] == cr.ACTION_OK
    assert transport.calls[0]["session_id"] is None
    assert cr.HANDOFF_MARKER in transport.calls[0]["prompt"]

    r2 = cr.run_task("doubao", "task", "prompt two", workspace=ws, state_dir=state_dir)
    assert r2["action"] == cr.ACTION_WARN
    assert transport.calls[1]["session_id"] == "s1"
    assert cr.WARN_INSTRUCTION in transport.calls[1]["prompt"]
    assert "50.0%" == f"{r2['usage_ratio'] * 100:.1f}%"

    r3 = cr.run_task("doubao", "task", "prompt three", workspace=ws, state_dir=state_dir)
    assert r3["action"] == cr.ACTION_CHECKPOINT
    assert transport.calls[2]["session_id"] == "s1"
    assert cr.CHECKPOINT_INSTRUCTION in transport.calls[2]["prompt"]

    r4 = cr.run_task("doubao", "task", "prompt four", workspace=ws, state_dir=state_dir)
    assert r4["action"] == cr.ACTION_ROTATE
    assert r4["rotated"] is True
    assert transport.calls[3]["session_id"] is None
    rotated_prompt = transport.calls[3]["prompt"]
    assert "goal alpha" in rotated_prompt
    assert "goals: ship" in rotated_prompt
    assert cr.HANDOFF_MARKER in rotated_prompt
    assert r4["state"]["used"] == 100
    assert r4["state"]["cumulative_visible_bytes"] == 50
    assert r4["state"]["rotations"] == 1

    r5 = cr.run_task("doubao", "task", "prompt five", workspace=ws, state_dir=state_dir)
    assert r5["action"] == cr.ACTION_OK
    assert transport.calls[4]["session_id"] == "s2"
    assert r5["state"]["turns"] == 5


def test_never_resume_and_projected_incoming(transport, tmp_path):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    transport.set_results(
        make_result("s1", used=240000, text="high", visible_bytes=100),
        make_result("s2", used=0, text="fresh", visible_bytes=100),
    )
    cr.run_task("doubao", "hard", "original goal hard", workspace=ws, state_dir=state_dir)
    r2 = cr.run_task("doubao", "hard", "continue", workspace=ws, state_dir=state_dir)
    assert r2["action"] == cr.ACTION_NEVER_RESUME
    assert r2["rotated"] is True
    assert transport.calls[1]["session_id"] is None
    assert "original goal hard" in transport.calls[1]["prompt"]

    transport.set_results(
        make_result("p1", used=224900, text="near limit", visible_bytes=100),
        make_result("p2", used=100, text="rotated", visible_bytes=100),
    )
    cr.run_task("doubao", "proj", "original goal proj", workspace=ws, state_dir=state_dir)
    r_proj = cr.run_task(
        "doubao", "proj", "x" * 500, workspace=ws, state_dir=state_dir
    )
    assert r_proj["action"] == cr.ACTION_ROTATE
    assert r_proj["rotated"] is True
    assert transport.calls[3]["session_id"] is None
    assert r_proj["projected_usage"] > r_proj["usage"]


def test_large_policy_and_window_cap(transport, tmp_path):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    transport.set_results(
        make_result("s1", used=0, window=100000),
        make_result("s1", used=0, window=100000),
        make_result("u1", used=0, window=600000),
        make_result("u1", used=0, window=600000),
    )
    cr.run_task(
        "doubao", "cap", "goal", workspace=ws, large=True, state_dir=state_dir
    )
    r2 = cr.run_task("doubao", "cap", "next", workspace=ws, state_dir=state_dir)
    assert r2["usage_limit"] == 100000
    assert r2["state"]["large"] is True

    cr.run_task(
        "doubao", "big", "goal", workspace=ws, large=True, state_dir=state_dir
    )
    r_big = cr.run_task("doubao", "big", "next", workspace=ws, state_dir=state_dir)
    assert r_big["usage_limit"] == 500000


def test_persistence_isolation_and_atomic_state_files(transport, tmp_path):
    ws1 = tmp_path / "ws1"
    ws2 = tmp_path / "ws2"
    state_dir = tmp_path / "state"
    transport.set_results(
        make_result("s1", used=1000, visible_bytes=300),
        make_result("s1", used=1500, visible_bytes=200),
        make_result("s2", used=50, visible_bytes=50),
        make_result("s3", used=50, visible_bytes=50),
        make_result("s4", used=50, visible_bytes=50),
    )

    cr.run_task("doubao", "t1", "goal one", workspace=ws1, state_dir=state_dir)
    r_same = cr.run_task(
        "doubao", "t1", "goal two", workspace=ws1, state_dir=state_dir
    )
    assert transport.calls[0]["session_id"] is None
    assert transport.calls[1]["session_id"] == "s1"
    assert r_same["state"]["turns"] == 2
    assert r_same["state"]["cumulative_visible_bytes"] == 500

    cr.run_task("doubao", "t2", "goal", workspace=ws1, state_dir=state_dir)
    assert transport.calls[2]["session_id"] is None

    cr.run_task("codebuddy", "t1", "goal", workspace=ws1, state_dir=state_dir)
    assert transport.calls[3]["session_id"] is None

    cr.run_task("doubao", "t1", "goal", workspace=ws2, state_dir=state_dir)
    assert transport.calls[4]["session_id"] is None

    key = cr.state_key(ws1, "doubao", "t1")
    path = state_dir / f"{key}.json"
    assert path.exists()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["session_id"] == "s1"
    assert saved["turns"] == 2
    assert list(state_dir.glob("*.tmp")) == []


def test_handoff_parsing_fallback_and_bound(transport, tmp_path):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    transport.set_results(
        make_result(
            "h1",
            used=100,
            text="answer\n<<<HANDOFF>>>\ngoals: ship\nfiles: a.py",
        ),
        make_result("h1", used=200, text="no marker here"),
        make_result("h2", used=100, text="<<<HANDOFF>>>\n" + "a" * 30000),
    )
    r1 = cr.run_task(
        "doubao", "h", "original goal text", workspace=ws, state_dir=state_dir
    )
    assert "goals: ship" in r1["handoff"]
    assert "files: a.py" in r1["handoff"]
    assert cr.HANDOFF_MARKER not in r1["handoff"]

    r2 = cr.run_task(
        "doubao", "h", "followup prompt", workspace=ws, state_dir=state_dir
    )
    assert "goals:" in r2["handoff"]
    assert "original goal text" in r2["handoff"]
    assert "no marker here" in r2["handoff"]
    assert len(r2["handoff"].encode("utf-8")) <= cr.MAX_HANDOFF_BYTES

    r_long = cr.run_task(
        "doubao", "h-long", "goal long", workspace=ws, state_dir=state_dir
    )
    assert len(r_long["handoff"].encode("utf-8")) <= cr.MAX_HANDOFF_BYTES
    assert r_long["handoff"]


def test_failures_preserve_state_lock_and_errors(transport, tmp_path):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    transport.set_results(make_result("f1", used=100, visible_bytes=50))
    cr.run_task("doubao", "f", "goal f", workspace=ws, state_dir=state_dir)
    path = state_dir / f"{cr.state_key(ws, 'doubao', 'f')}.json"
    before = json.loads(path.read_text(encoding="utf-8"))

    transport.set_results(RuntimeError("boom"))
    with pytest.raises(RuntimeError, match="boom"):
        cr.run_task("doubao", "f", "fails", workspace=ws, state_dir=state_dir)
    assert json.loads(path.read_text(encoding="utf-8")) == before

    transport.set_results({"session_id": "f1"})
    with pytest.raises(ValueError, match="missing keys"):
        cr.run_task("doubao", "f", "bad result", workspace=ws, state_dir=state_dir)
    assert json.loads(path.read_text(encoding="utf-8")) == before

    transport.set_results(make_result("f1", used=200, visible_bytes=25))
    r = cr.run_task("doubao", "f", "works", workspace=ws, state_dir=state_dir)
    assert transport.calls[-1]["session_id"] == "f1"
    assert r["state"]["turns"] == 2
    assert r["state"]["cumulative_visible_bytes"] == 75


def test_concurrent_updates_are_serialized(transport, tmp_path):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"

    def handler(provider, workspace, prompt, session_id, seq):
        time.sleep(0.05)
        return make_result(
            session_id=session_id or "c1",
            used=seq * 10,
            visible_bytes=10,
            text=f"r{seq} <<<HANDOFF>>>\ngoals: concurrent",
        )

    transport.set_fn(handler)
    errors = []
    results = []

    def worker():
        try:
            results.append(
                cr.run_task(
                    "doubao",
                    "concurrent",
                    "goal",
                    workspace=ws,
                    state_dir=state_dir,
                )
            )
        except Exception as exc:  # pragma: no cover - surfaced by assertion
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(results) == 2
    assert sorted(
        (call["session_id"] or "") for call in transport.calls
    ) == ["", "c1"]
    state_path = state_dir / f"{cr.state_key(ws, 'doubao', 'concurrent')}.json"
    saved = json.loads(state_path.read_text(encoding="utf-8"))
    assert saved["turns"] == 2
    assert saved["cumulative_visible_bytes"] == 20


def test_cli_status_output_and_no_extra_call(transport, tmp_path, monkeypatch, capsys):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    monkeypatch.setattr(cr, "STATE_DIR", state_dir)
    transport.set_results(
        make_result("c1", used=150000, text="reply one", visible_bytes=120),
        make_result("c1", used=150000, text="reply two", visible_bytes=120),
    )

    rc = cr.main(["doubao", "cli-task", "goal prompt", "--workspace", str(ws)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "reply one" in out
    assert "source: estimated" in out
    assert "action: ok" in out
    assert "usage:" in out

    rc = cr.main(["doubao", "cli-task", "next prompt", "--workspace", str(ws)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "reply two" in out
    assert "50.0%" in out
    assert "source: reported" in out
    assert "action: warn_reduce_rereads" in out
    assert "projected:" in out

    calls_before = len(transport.calls)
    rc = cr.main(["doubao", "cli-task", "--workspace", str(ws), "--status"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "50.0%" in out
    assert "source: reported" in out
    assert "action: warn_reduce_rereads" in out
    assert len(transport.calls) == calls_before


def test_cli_error_returns_nonzero(transport, tmp_path, monkeypatch, capsys):
    ws = tmp_path / "ws"
    monkeypatch.setattr(cr, "STATE_DIR", tmp_path / "state")
    transport.set_fn(lambda *args: (_ for _ in ()).throw(RuntimeError("explode")))
    rc = cr.main(["doubao", "cli-fail", "prompt", "--workspace", str(ws)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "explode" in captured.err


def test_project_brief_only_for_repo_workspace_fresh_or_rotated(transport, tmp_path):
    state_dir = tmp_path / "state"
    transport.set_results(
        make_result("r1", used=100, visible_bytes=10),
        make_result("r1", used=230000, visible_bytes=10),
        make_result("r2", used=100, visible_bytes=10),
        make_result("o1", used=100, visible_bytes=10),
    )

    cr.run_task("doubao", "brief", "goal", workspace=cr.REPO_ROOT, state_dir=state_dir)
    fresh_prompt = transport.calls[0]["prompt"]
    assert fresh_prompt.startswith(cr.PROJECT_BRIEF)
    assert "agent协作" in fresh_prompt
    assert "Agent Engineering Hub" in fresh_prompt
    normalized_fresh = fresh_prompt.replace("\r\n", "\n")
    for name in cr.MEMORY_FILES:
        path = cr.REPO_ROOT / name
        data = path.read_bytes()
        if len(data) > cr.MEMORY_FILE_BYTES:
            assert (
                f"## {name}\n[未加载，请核对文件路径、编码及大小]"
                in normalized_fresh
            )
        else:
            note = data.decode("utf-8-sig").strip().replace("\r\n", "\n")
            assert note and note in normalized_fresh
    assert "Python 3.12" in fresh_prompt
    assert "FastAPI" in fresh_prompt
    assert "SQLite" in fresh_prompt
    assert "README" in fresh_prompt
    assert "backend/agents/base.py" in fresh_prompt
    assert "task_id" in fresh_prompt and "run_id" in fresh_prompt
    assert "Codex designs and reviews" in fresh_prompt

    cr.run_task("doubao", "brief", "more", workspace=cr.REPO_ROOT, state_dir=state_dir)
    assert cr.PROJECT_BRIEF not in transport.calls[1]["prompt"]
    assert "<<<PROJECT_MEMORY>>>" not in transport.calls[1]["prompt"]

    r_rot = cr.run_task(
        "doubao", "brief", "next", workspace=cr.REPO_ROOT, state_dir=state_dir
    )
    assert r_rot["rotated"] is True
    assert transport.calls[2]["prompt"].startswith(cr.PROJECT_BRIEF)
    assert "<<<PROJECT_MEMORY>>>" in transport.calls[2]["prompt"]
    assert "<<<SESSION_ROTATION>>>" in transport.calls[2]["prompt"]

    cr.run_task("doubao", "brief", "goal", workspace=tmp_path / "other", state_dir=state_dir)
    assert cr.PROJECT_BRIEF not in transport.calls[3]["prompt"]
    assert "<<<PROJECT_MEMORY>>>" not in transport.calls[3]["prompt"]


def test_memory_reloads_only_curated_bounded_notes(tmp_path, monkeypatch):
    monkeypatch.setattr(cr, "REPO_ROOT", tmp_path)
    status = tmp_path / "docs/memory/STATUS.md"
    status.parent.mkdir(parents=True)
    status.write_text("旧进度", encoding="utf-8")
    (status.parent / "private.md").write_text("private-data", encoding="utf-8")
    assert "旧进度" in cr._project_memory()
    status.write_text("新进度", encoding="utf-8")
    memory = cr._project_memory()
    assert "新进度" in memory and "旧进度" not in memory
    assert "private-data" not in memory and "未加载" in memory
    for content in (b"secret" * cr.MEMORY_FILE_BYTES, b"secret\xff"):
        status.write_bytes(content)
        assert "secret" not in cr._project_memory()


def test_fresh_status_has_estimate_without_transport_call(transport, tmp_path):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    info = cr.get_status("doubao", "missing", workspace=ws, state_dir=state_dir)
    assert info["exists"] is False
    assert info["session_id"] is None
    assert info["usage_source"] == "estimated"
    assert info["usage"] == cr.BASE_USAGE_TOKENS
    assert info["action"] == cr.ACTION_OK
    assert transport.calls == []
    assert not (
        state_dir / f"{cr.state_key(ws, 'doubao', 'missing')}.json"
    ).exists()


@pytest.mark.parametrize(
    "provider,prompt,expected",
    [
        ("doubao", "修复 README 里的错别字", "low"),
        ("codebuddy", "做一次局部文案修改", "low"),
        ("doubao", "实现订单金额汇总计算函数", "medium"),
        ("codebuddy", "补充字符串处理的日期解析能力", "medium"),
        ("doubao", "调整权限校验逻辑", "high"),
        ("codebuddy", "跨模块修改任务与运行的数据结构", "high"),
        ("doubao", "新增数据库迁移以补充字段", "high"),
        ("codebuddy", "create a database migration for the new column", "high"),
    ],
)
def test_effort_auto_classifies_original_task(
    transport, tmp_path, provider, prompt, expected
):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    transport.set_results(make_result("s1", used=100, visible_bytes=10))

    cr.run_task(
        provider,
        f"effort-{expected}-{abs(hash(prompt))}",
        prompt,
        workspace=ws,
        state_dir=state_dir,
    )

    assert transport.calls[-1]["effort"] == expected


def test_effort_explicit_overrides_auto_classification(transport, tmp_path):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    transport.set_results(
        make_result("s1", used=100, visible_bytes=10),
        make_result("s2", used=100, visible_bytes=10),
        make_result("s3", used=100, visible_bytes=10),
        make_result("s4", used=100, visible_bytes=10),
    )

    cr.run_task(
        "doubao",
        "explicit-low",
        "调整权限并执行数据库迁移",
        workspace=ws,
        state_dir=state_dir,
        effort="low",
    )
    assert transport.calls[0]["effort"] == "low"

    cr.run_task(
        "codebuddy",
        "explicit-high",
        "修复 README 里的错别字",
        workspace=ws,
        state_dir=state_dir,
        effort="high",
    )
    assert transport.calls[1]["effort"] == "high"

    cr.run_task(
        "doubao",
        "explicit-medium",
        "修复 README 里的错别字",
        workspace=ws,
        state_dir=state_dir,
        effort="medium",
    )
    assert transport.calls[2]["effort"] == "medium"

    cr.run_task(
        "doubao",
        "explicit-auto",
        "修复 README 里的错别字",
        workspace=ws,
        state_dir=state_dir,
        effort="auto",
    )
    assert transport.calls[3]["effort"] == "low"


@pytest.mark.parametrize("bad", ["fast", "extreme", "", "max"])
def test_invalid_effort_rejected_without_transport_call(transport, tmp_path, bad):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    with pytest.raises(ValueError):
        cr.run_task(
            "doubao",
            "bad-effort",
            "修复 README 里的错别字",
            workspace=ws,
            state_dir=state_dir,
            effort=bad,
        )
    assert transport.calls == []


def test_auto_effort_reclassifies_current_prompt_on_resume(transport, tmp_path):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    transport.set_results(
        make_result(
            "s1",
            used=100,
            text="ok\n<<<HANDOFF>>>\ngoals: typo\nnotes: 权限 跨模块 迁移",
            visible_bytes=10,
        ),
        make_result("s1", used=200, text="done", visible_bytes=10),
        make_result("s1", used=300, text="plain", visible_bytes=10),
    )

    cr.run_task(
        "doubao",
        "resume-effort",
        "修复 README 里的错别字",
        workspace=ws,
        state_dir=state_dir,
    )
    assert transport.calls[0]["session_id"] is None
    assert transport.calls[0]["effort"] == "low"

    cr.run_task(
        "doubao",
        "resume-effort",
        "请调整权限并执行跨模块数据库迁移",
        workspace=ws,
        state_dir=state_dir,
    )
    assert transport.calls[1]["session_id"] == "s1"
    assert transport.calls[1]["effort"] == "high"

    cr.run_task(
        "doubao",
        "resume-effort",
        "实现订单金额汇总计算函数",
        workspace=ws,
        state_dir=state_dir,
    )
    assert transport.calls[2]["session_id"] == "s1"
    assert transport.calls[2]["effort"] == "medium"


def test_auto_effort_reclassified_from_current_prompt_on_rotation(transport, tmp_path):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    transport.set_results(
        make_result("h1", used=240000, text="high", visible_bytes=10),
        make_result("h2", used=100, text="fresh", visible_bytes=10),
    )

    cr.run_task(
        "codebuddy",
        "rotate-effort",
        "调整权限配置",
        workspace=ws,
        state_dir=state_dir,
    )
    result = cr.run_task(
        "codebuddy",
        "rotate-effort",
        "修复 README 里的错别字",
        workspace=ws,
        state_dir=state_dir,
    )

    assert result["rotated"] is True
    rotated_call = transport.calls[1]
    assert rotated_call["session_id"] is None
    assert rotated_call["effort"] == "low"
    assert "<<<SESSION_ROTATION>>>" in rotated_call["prompt"]
    assert "调整权限配置" in rotated_call["prompt"]


def test_auto_effort_ignores_large_flag(transport, tmp_path):
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    transport.set_results(
        make_result("s1", used=100, window=600000, visible_bytes=10),
        make_result("s2", used=100, window=600000, visible_bytes=10),
    )

    r_simple = cr.run_task(
        "doubao",
        "large-simple",
        "修复 README 里的错别字",
        workspace=ws,
        large=True,
        state_dir=state_dir,
    )
    assert transport.calls[0]["effort"] == "low"
    assert r_simple["state"]["large"] is True
    assert r_simple["usage_limit"] == cr.LARGE_POLICY_LIMIT

    r_high = cr.run_task(
        "codebuddy",
        "large-high",
        "调整权限配置",
        workspace=ws,
        large=False,
        state_dir=state_dir,
    )
    assert transport.calls[1]["effort"] == "high"
    assert r_high["state"]["large"] is False
    assert r_high["usage_limit"] == cr.DEFAULT_POLICY_LIMIT


def test_auto_effort_ignores_injected_project_memory(
    transport, tmp_path, monkeypatch
):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "AGENTS.md").write_text(
        "权限 跨模块 数据库迁移 高风险", encoding="utf-8"
    )
    monkeypatch.setattr(cr, "REPO_ROOT", repo)
    state_dir = tmp_path / "state"
    transport.set_results(make_result("s1", used=100, visible_bytes=10))

    cr.run_task(
        "doubao",
        "brief-effort",
        "修复 README 里的错别字",
        workspace=repo,
        state_dir=state_dir,
    )

    call = transport.calls[0]
    assert call["prompt"].startswith(cr.PROJECT_BRIEF)
    assert "数据库迁移" in call["prompt"]
    assert call["effort"] == "low"


def test_cli_effort_option_is_forwarded(transport, tmp_path, monkeypatch, capsys):
    ws = tmp_path / "ws"
    monkeypatch.setattr(cr, "STATE_DIR", tmp_path / "state")
    transport.set_results(
        make_result("c1", used=100, text="ok", visible_bytes=10),
        make_result("c1", used=200, text="auto okay", visible_bytes=10),
        make_result("c2", used=100, text="default okay", visible_bytes=10),
    )

    rc = cr.main(
        [
            "doubao",
            "cli-effort-option",
            "修复 README 里的错别字",
            "--workspace",
            str(ws),
            "--effort",
            "high",
        ]
    )

    assert rc == 0
    assert transport.calls[-1]["effort"] == "high"
    out = capsys.readouterr().out
    assert "ok" in out
    assert "effort: high (explicit --effort=high)" in out

    rc = cr.main(
        [
            "doubao",
            "cli-effort-option",
            "修复 README 里的错别字",
            "--workspace",
            str(ws),
            "--effort",
            "auto",
        ]
    )
    assert rc == 0
    assert transport.calls[-1]["effort"] == "low"
    assert "effort: low" in capsys.readouterr().out

    rc = cr.main(
        [
            "doubao",
            "cli-effort-option",
            "调整权限配置",
            "--workspace",
            str(ws),
        ]
    )
    assert rc == 0
    assert transport.calls[-1]["effort"] == "high"
    assert "effort: high" in capsys.readouterr().out
