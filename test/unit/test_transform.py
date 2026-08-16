"""tmb.transform: lang detection, red-risk marking, verify gate, full run (mocked LLM)."""
import json
from pathlib import Path

import pytest

from tmb import transform


def make_skill(tmp_path, verify_rc=0):
    """A fake skill whose verify.py just exits with verify_rc."""
    sdir = tmp_path / "skill"
    (sdir / "scripts").mkdir(parents=True)
    (sdir / "scripts" / "verify.py").write_text(
        "import sys\nprint('fake verify')\nsys.exit(%d)\n" % verify_rc)
    return {"id": "fake-skill",
            "fm": {"recipe": "fake-skill", "target": "Fake Cloud",
                   "languages": ["python"], "domain_guide": "domains/python.md"},
            "dir": sdir}


def make_plan(src):
    return {
        "recipe": "fake-skill",
        "target": "Fake Cloud",
        "scope": ["application"],
        "strategy": "x",
        "build_changes": [
            {"file": "requirements.txt", "change": "switch deps", "risk": "low"},
        ],
        "items": [
            {"path": "src/uploader.py", "language": "python", "obj_type": "file",
             "level": "green", "change": "rewrite SDK calls"},
            {"path": "src/keep.py", "language": "python", "obj_type": "file",
             "level": "blue", "change": "no change"},
        ],
        "risks": [
            {"severity": "high",
             "point": "src/uploader.py needs manual IAM review",
             "min_human_step": "manual"},
        ],
        "heal": {},
    }


# --- _lang_for ---

def test_lang_for():
    assert transform._lang_for("pom.xml") == "java"
    assert transform._lang_for("requirements.txt") == "python"
    assert transform._lang_for("CMakeLists.txt") == "cpp"
    assert transform._lang_for("app.py") == "python"
    assert transform._lang_for("Foo.java") == "java"
    assert transform._lang_for("main.cpp") == "cpp"
    assert transform._lang_for("proc.sql") == "sql"
    assert transform._lang_for("app.yml") == "config"
    assert transform._lang_for("config.properties") == "config"
    assert transform._lang_for("settings.env") == "config"


# --- _mark_risks_in_out ---

def test_mark_risks_prepends_and_preserves(tmp_path):
    out = tmp_path / "out"
    (out / "src").mkdir(parents=True)
    f = out / "src" / "uploader.py"
    f.write_text("print('hi')\n")
    plan = {"risks": [{"point": "src/uploader.py manual IAM review", "min_human_step": "x"}]}
    marked = transform._mark_risks_in_out(plan, out)
    assert len(marked) == 1
    assert marked[0]["path"] == "src/uploader.py"
    txt = f.read_text()
    assert "tmb-uncertain" in txt
    assert "print('hi')\n" in txt  # body preserved verbatim after marker
    assert txt.startswith("# tmb-uncertain")


def test_mark_risks_xml_block_comment(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    f = out / "mapper.xml"
    f.write_text("<mapper/>\n")
    plan = {"risks": [{"point": "mapper.xml embedded sql", "min_human_step": "x"}]}
    transform._mark_risks_in_out(plan, out)
    assert f.read_text().startswith("<!-- tmb-uncertain")


def test_mark_risks_skips_already_marked(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    f = out / "a.sql"
    f.write_text("-- tmb-uncertain already here\nSELECT 1;\n")
    plan = {"risks": [{"point": "a.sql something", "min_human_step": "x"}]}
    marked = transform._mark_risks_in_out(plan, out)
    assert marked == []
    assert "-- tmb-uncertain already here" in f.read_text()


def test_mark_risks_missing_file_ignored(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    plan = {"risks": [{"point": "not-there.sql manual", "min_human_step": "x"}]}
    assert transform._mark_risks_in_out(plan, out) == []


# --- _run_verify ---

def test_run_verify_uses_skill_script(tmp_path):
    skill = make_skill(tmp_path, verify_rc=0)
    res = transform._run_verify(skill, tmp_path / "out")
    assert res["ok"] is True
    assert "fake verify" in res["output"]
    assert res["skipped"] is False


def test_run_verify_failure(tmp_path):
    skill = make_skill(tmp_path, verify_rc=1)
    res = transform._run_verify(skill, tmp_path / "out")
    assert res["ok"] is False


def test_run_verify_missing_script_skipped(tmp_path):
    skill = {"id": "s", "fm": {}, "dir": tmp_path / "no-scripts"}
    res = transform._run_verify(skill, tmp_path / "out")
    assert res["ok"] is True and res["skipped"] is True


# --- transform.run end-to-end (mocked LLM) ---

def _llm_side_effect(user_prompt, tmp_path, out_root):
    """Return a migrated file for transform prompts, keyed off the File: line."""
    import re
    m = re.search(r"File: ([\w./-]+)", user_prompt)
    rel = m.group(1) if m else "unknown"
    if "ERROR_LOG" in user_prompt:      # heal prompt
        return f"# healed {rel}\nFIXED = True\n", {"prompt_tokens": 1, "completion_tokens": 1}
    name = rel.replace("/", "_")
    return (f"# migrated {rel}\n"
            f"from qcloud_cos import CosS3Client\n"
            f"REGION = 'ap-guangzhou'  # {name}\n"), {"prompt_tokens": 2, "completion_tokens": 3}


def test_transform_run_full(tmp_project, tmp_path, monkeypatch):
    skill = make_skill(tmp_project.parent)  # verify passes
    plan_obj = make_plan(tmp_project)
    out_dir = tmp_path / "job"

    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _llm_side_effect(user, tmp_path, out_dir))

    state = transform.run(tmp_project, skill, out_dir, plan_obj,
                          model="x", verbose=False)

    # mirror produced the full tree
    assert (out_dir / "out" / "README.md").exists()
    assert (out_dir / "out" / "src" / "keep.py").read_text() == "# this file needs no change\nVALUE = 42\n"

    # green rewrite landed
    uploader = (out_dir / "out" / "src" / "uploader.py").read_text()
    assert "qcloud_cos" in uploader
    assert "tmb-uncertain" in uploader  # red-risk marker prepended
    # blue item untouched
    assert "VALUE = 42" in (out_dir / "out" / "src" / "keep.py").read_text()

    # changes recorded with correct levels (uploader.py has green + red-mark)
    up_levels = {c["level"] for c in state["changes"] if c["path"] == "src/uploader.py"}
    assert "green" in up_levels and "red" in up_levels
    assert {c["level"] for c in state["changes"] if c["path"] == "src/keep.py"} == {"blue"}
    assert {c["level"] for c in state["changes"] if c["path"] == "requirements.txt"} == {"green"}
    assert state["verify"]["ok"] is True
    assert state["applied"] is False
    assert state["usage"]["in"] > 0

    # transform.json persisted and parseable
    tj = json.loads((out_dir / "transform.json").read_text())
    assert tj["verify"]["ok"] is True
    assert len(tj["changes"]) >= 4


def test_transform_run_apply_and_backup(tmp_project, tmp_path, monkeypatch):
    skill = make_skill(tmp_project.parent)
    plan_obj = make_plan(tmp_project)
    out_dir = tmp_path / "job"
    # pin the backup root into tmp so the test doesn't write repo/.tmb/backup
    monkeypatch.setattr("tmb.fsutil.BACKUP_DIR", str(tmp_path / "backups"))

    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _llm_side_effect(user, tmp_path, out_dir))

    state = transform.run(tmp_project, skill, out_dir, plan_obj,
                          apply=True, model="x", verbose=False)

    assert state["applied"] is True
    backup = state["backup"]
    assert Path(backup).exists()
    src_text = (tmp_project / "src" / "uploader.py").read_text()
    assert "qcloud_cos" in src_text          # applied back to source
    assert "tmb-uncertain" in src_text
    # blue file untouched in source
    assert "VALUE = 42" in (tmp_project / "src" / "keep.py").read_text()

    # backup holds the pre-apply originals
    assert "boto3" in (Path(backup) / "src" / "uploader.py").read_text()


def test_transform_run_verify_fail_exits_state(tmp_project, tmp_path, monkeypatch):
    skill = make_skill(tmp_project.parent, verify_rc=1)
    plan_obj = make_plan(tmp_project)
    out_dir = tmp_path / "job"
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _llm_side_effect(user, tmp_path, out_dir))
    state = transform.run(tmp_project, skill, out_dir, plan_obj, model="x", verbose=False)
    assert state["verify"]["ok"] is False
    assert "fake verify" in state["verify"]["output"]


def test_transform_run_heal_loop(tmp_project, tmp_path, monkeypatch):
    """Build fails round 1 -> heal rewrites the file -> build passes round 2."""
    skill = make_skill(tmp_project.parent)
    plan_obj = make_plan(tmp_project)
    plan_obj["heal"] = {
        "build": "python3 -c 'import sys; sys.exit(1)'",  # always fails first
        "rounds": 2,
    }
    out_dir = tmp_path / "job"
    # make the build command fail only on the first invocation, pass on the second
    calls = {"n": 0}

    def flaky_build(cmd, cwd=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return 1, "SyntaxError: src/uploader.py:3 bad token"
        return 0, "build ok"

    monkeypatch.setattr(transform, "_run_shell", flaky_build)
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _llm_side_effect(user, tmp_path, out_dir))

    state = transform.run(tmp_project, skill, out_dir, plan_obj,
                          heal_rounds=2, model="x", verbose=False)
    assert len(state["heal_log"]) >= 2
    assert state["heal_log"][-1]["passed"] is True
    # healed files marked in changes
    healed = [c for c in state["changes"] if c["healed"]]
    assert healed, "at least one change should be marked healed"


def test_transform_run_parallel_jobs(tmp_project, tmp_path, monkeypatch):
    skill = make_skill(tmp_project.parent)
    plan_obj = make_plan(tmp_project)
    out_dir = tmp_path / "job"
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _llm_side_effect(user, tmp_path, out_dir))
    state = transform.run(tmp_project, skill, out_dir, plan_obj,
                          jobs=2, model="x", verbose=False)
    assert len(state["changes"]) >= 4  # same outcome under concurrency


def test_transform_run_blue_only_no_llm_calls(tmp_path, monkeypatch):
    """A plan with only blue items and no build_changes must not call the LLM."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.py").write_text("A = 1\n")
    skill = make_skill(src.parent, verify_rc=0)
    plan_obj = {"recipe": "fake-skill", "target": "T", "scope": [],
                "items": [{"path": "a.py", "language": "python", "obj_type": "file",
                           "level": "blue", "change": ""}],
                "build_changes": [], "risks": [], "heal": {}}
    out_dir = tmp_path / "job"
    called = []
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: called.append(1) or ("x", None))
    state = transform.run(src, skill, out_dir, plan_obj, model="x", verbose=False)
    assert called == []
    assert (out_dir / "out" / "a.py").read_text() == "A = 1\n"
    assert state["changes"][0]["level"] == "blue"
