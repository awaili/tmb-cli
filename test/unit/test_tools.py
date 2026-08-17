"""tmb.tools: the agent's tool surface — read/write/list/grep/build/verify/plan/spawn.

Stdlib-only; run_build/run_verify use real subprocesses against tiny fixture trees,
the spawn path uses a mocked chat_tools backend.
"""
import json
from pathlib import Path

import pytest

from tmb import tools as tools_mod
from tmb.tools import Tools


def make_roots(tmp_path):
    src = tmp_path / "src"
    out = tmp_path / "out"
    (src / "deep").mkdir(parents=True)
    (out / "deep").mkdir(parents=True)
    (src / "deep" / "only_src.py").write_text("SRC = 1\nboto3\n")
    # a file present in both -> out wins on resolve
    (src / "both.py").write_text("FROM_SRC = 1\n")
    (out / "both.py").write_text("FROM_OUT = 2\n")
    (out / "deep" / "only_out.py").write_text("OUT = 3\nimport boto3\n")
    (out / "README.md").write_text("# hi\n")
    return src, out


def make_skill(tmp_path, verify_rc=0, with_verify=True):
    sdir = tmp_path / "skill"
    (sdir / "scripts").mkdir(parents=True)
    if with_verify:
        (sdir / "scripts" / "verify.py").write_text(
            "import sys\nprint('verify out')\nsys.exit(%d)\n" % verify_rc)
    return {"id": "fake-skill",
            "fm": {"recipe": "fake-skill", "target": "Fake Cloud", "languages": ["python"]},
            "dir": sdir}


# --- dispatch plumbing ---

def test_dispatch_unknown_tool_returns_error(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    assert t.dispatch("does_not_exist", "{}").startswith("ERROR: unknown tool")


def test_dispatch_bad_json_args_treated_as_empty(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    # malformed JSON must not raise; args become {} and read_file runs (empty
    # path resolves to the out dir -> read_text fails, caught as an ERROR string)
    res = t.dispatch("read_file", "{not json")
    assert res.startswith("ERROR:")


def test_dispatch_empty_args_string_ok(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    # empty string args -> {} ; list_dir with no path lists root
    assert "README.md" in t.dispatch("list_dir", "")


def test_dispatch_swallows_implementation_exception(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))

    def boom(_args):
        raise RuntimeError("kaboom")

    t._t_read_file = boom
    res = t.dispatch("read_file", "{}")
    assert res.startswith("ERROR: RuntimeError: kaboom")


# --- read_file ---

def test_read_file_resolves_out_over_src(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    assert "FROM_OUT" in t._t_read_file({"path": "both.py"})


def test_read_file_falls_back_to_src(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    assert "SRC = 1" in t._t_read_file({"path": "deep/only_src.py"})


def test_read_file_missing_returns_error(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    assert "not found" in t._t_read_file({"path": "nope.py"})


def test_read_file_truncates_large_file(tmp_path):
    src, out = make_roots(tmp_path)
    big = out / "big.txt"
    big.write_text("x" * (tools_mod.MAX_READ + 500))
    t = Tools(out, src, {}, make_skill(tmp_path))
    res = t._t_read_file({"path": "big.txt"})
    assert "[truncated" in res
    assert len(res) < big.stat().st_size


# --- write_file ---

def test_write_file_writes_under_out_and_creates_dirs(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    res = t._t_write_file({"path": "new/dir/f.py", "content": "Z = 9\n"})
    assert "wrote new/dir/f.py" in res
    assert (out / "new" / "dir" / "f.py").read_text() == "Z = 9\n"
    # writes never land in source
    assert not (src / "new").exists()


# --- list_dir ---

def test_list_dir_recursive(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    listing = t._t_list_dir({"path": ""}).splitlines()
    assert "both.py" in listing
    assert "deep/only_out.py" in listing
    assert "README.md" in listing


def test_list_dir_subdir(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    listing = t._t_list_dir({"path": "deep"})
    assert "only_out.py" in listing
    assert "only_src.py" not in listing  # only_src is in src, not out


def test_list_dir_missing_returns_error(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    assert "dir not found" in t._t_list_dir({"path": "nope"})


def test_list_dir_empty(tmp_path):
    src, out = make_roots(tmp_path)
    empty = out / "empty"
    empty.mkdir()
    t = Tools(out, src, {}, make_skill(tmp_path))
    assert t._t_list_dir({"path": "empty"}) == "(empty)"


# --- grep ---

def test_grep_finds_matches(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    res = t._t_grep({"pattern": "boto3"})
    assert "only_out.py" in res
    # only_src.py lives in src, not out -> not grepped
    assert "only_src.py" not in res


def test_grep_no_matches(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    assert t._t_grep({"pattern": "zzzzz"}) == "(no matches)"


def test_grep_bad_regex_returns_error(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    assert "bad regex" in t._t_grep({"pattern": "[unbalanced"})


def test_grep_caps_at_max(tmp_path):
    src, out = make_roots(tmp_path)
    # seed many matching lines across files
    for i in range(tools_mod.MAX_GREP + 20):
        (out / ("f%d.py" % i)).write_text("MATCHMARKER\n")
    t = Tools(out, src, {}, make_skill(tmp_path))
    res = t._t_grep({"pattern": "MATCHMARKER"})
    n = len([l for l in res.splitlines() if l.strip()])
    assert n == tools_mod.MAX_GREP


# --- run_build ---

def test_run_build_reports_rc_and_output(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    res = t._t_run_build({"command": "echo hello-build"})
    assert res.startswith("rc=0")
    assert "hello-build" in res
    # runs with cwd = out_root
    res2 = t._t_run_build({"command": "test -f README.md && echo found"})
    assert "found" in res2


def test_run_build_failure_rc(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    assert t._t_run_build({"command": "exit 7"}).startswith("rc=7")


def test_run_build_empty_command(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    assert t._t_run_build({"command": ""}) == "ERROR: empty command"


def test_run_build_timeout(tmp_path, monkeypatch):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    import subprocess as sp

    def boom(*a, **kw):
        raise sp.TimeoutExpired(cmd="x", timeout=1)

    monkeypatch.setattr(sp, "run", boom)
    res = t._t_run_build({"command": "sleep 999"})
    assert res.startswith("rc=124") and "timeout" in res


# --- run_verify ---

def test_run_verify_pass(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path, verify_rc=0))
    res = t._t_run_verify({})
    assert res.startswith("ok=true")
    assert "verify out" in res


def test_run_verify_fail(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path, verify_rc=2))
    assert t._t_run_verify({}).startswith("ok=false")


def test_run_verify_no_script(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path, with_verify=False))
    res = t._t_run_verify({})
    assert res.startswith("ok=true")
    assert "no verify.py" in res


# --- read_plan ---

def test_read_plan_returns_json_truncated(tmp_path):
    src, out = make_roots(tmp_path)
    plan = {"recipe": "x", "items": [{"path": "a", "change": "c"}]}
    t = Tools(out, src, plan, make_skill(tmp_path))
    res = t._t_read_plan({})
    assert json.loads(res)["recipe"] == "x"


def test_read_plan_truncates_huge_plan(tmp_path):
    src, out = make_roots(tmp_path)
    plan = {"big": "y" * (tools_mod.MAX_READ + 500)}
    t = Tools(out, src, plan, make_skill(tmp_path))
    assert len(t._t_read_plan({})) <= tools_mod.MAX_READ


# --- schemas / spawn gating ---

def test_schemas_basic_set(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path))
    names = {s["function"]["name"] for s in t.schemas()}
    assert {"read_file", "write_file", "list_dir", "grep",
            "run_build", "run_verify", "read_plan"} <= names
    assert "spawn_subagent" not in names  # can_spawn=False


def test_schemas_adds_spawn_when_can_spawn(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path), can_spawn=True)
    names = {s["function"]["name"] for s in t.schemas()}
    assert "spawn_subagent" in names


def test_spawn_blocked_when_cannot_spawn(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path), can_spawn=False)
    assert "not permitted" in t._t_spawn_subagent({"task": "do thing"})


def test_spawn_empty_task(tmp_path):
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path), can_spawn=True)
    assert "empty task" in t._t_spawn_subagent({"task": "   "})


def test_spawn_subagent_runs_and_summarizes(tmp_path, monkeypatch):
    src, out = make_roots(tmp_path)
    # child agent immediately finishes (no tool_calls) -> returns the content
    monkeypatch.setattr("tmb.agent.llm.chat_tools",
                        lambda msgs, tools, **kw: ("child done summary", None,
                                                   {"prompt_tokens": 1, "completion_tokens": 2}))
    t = Tools(out, src, {}, make_skill(tmp_path), can_spawn=True,
              model="m", max_steps=3)
    res = t._t_spawn_subagent({"task": "fix the persistence layer"})
    assert "child done summary" in res
    assert "depth=1" in res
    # spawning does not revoke the parent's own spawn capability
    names = {s["function"]["name"] for s in t.schemas()}
    assert "spawn_subagent" in names


def test_spawn_child_cannot_spawn_again(tmp_path, monkeypatch):
    """A spawned child gets can_spawn=False, so its schemas lack spawn_subagent."""
    captured = {}

    def chat(msgs, tools, **kw):
        captured["tools"] = tools
        return "ok", None, {"prompt_tokens": 1, "completion_tokens": 1}

    monkeypatch.setattr("tmb.agent.llm.chat_tools", chat)
    src, out = make_roots(tmp_path)
    t = Tools(out, src, {}, make_skill(tmp_path), can_spawn=True, model="m")
    t._t_spawn_subagent({"task": "x"})
    child_tool_names = {s["function"]["name"] for s in captured["tools"]}
    assert "spawn_subagent" not in child_tool_names