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
    assert transform._lang_for("go.mod") == "go"
    assert transform._lang_for("package.json") == "javascript"
    assert transform._lang_for("composer.json") == "php"
    assert transform._lang_for("Gemfile") == "ruby"
    assert transform._lang_for("App.csproj") == "csharp"
    assert transform._lang_for("app.py") == "python"
    assert transform._lang_for("Foo.java") == "java"
    assert transform._lang_for("Foo.kt") == "java"
    assert transform._lang_for("Bar.scala") == "java"
    assert transform._lang_for("main.cpp") == "cpp"
    assert transform._lang_for("main.go") == "go"
    assert transform._lang_for("app.js") == "javascript"
    assert transform._lang_for("app.ts") == "javascript"
    assert transform._lang_for("App.cs") == "csharp"
    assert transform._lang_for("up.php") == "php"
    assert transform._lang_for("up.rb") == "ruby"
    assert transform._lang_for("proc.sql") == "sql"
    assert transform._lang_for("app.yml") == "config"
    assert transform._lang_for("app.yaml") == "config"
    assert transform._lang_for("config.properties") == "config"
    assert transform._lang_for("settings.env") == "config"
    assert transform._lang_for("app.conf") == "config"
    assert transform._lang_for("app.ini") == "config"
    assert transform._lang_for("build.gradle.kts") == "java"
    assert transform._lang_for("meson.build") == "cpp"
    assert transform._lang_for("conanfile.txt") == "cpp"
    assert transform._lang_for("packages.config") == "csharp"
    assert transform._lang_for("App.csproj") == "csharp"
    assert transform._lang_for("App.fsproj") == "csharp"
    assert transform._lang_for("App.vbproj") == "csharp"
    assert transform._lang_for("App.props") == "csharp"
    assert transform._lang_for("App.targets") == "csharp"
    assert transform._lang_for("app.mjs") == "javascript"
    assert transform._lang_for("app.cjs") == "javascript"
    assert transform._lang_for("app.jsx") == "javascript"
    assert transform._lang_for("app.tsx") == "javascript"
    assert transform._lang_for("Foo.kts") == "java"
    assert transform._lang_for("Foo.sc") == "java"
    assert transform._lang_for("app.cc") == "cpp"
    assert transform._lang_for("app.cxx") == "cpp"
    assert transform._lang_for("app.h") == "cpp"
    assert transform._lang_for("app.hpp") == "cpp"
    assert transform._lang_for("proc.pks") == "sql"
    assert transform._lang_for("proc.pkb") == "sql"
    assert transform._lang_for("proc.trg") == "sql"
    assert transform._lang_for("proc.vw") == "sql"
    assert transform._lang_for("proc.func") == "sql"
    assert transform._lang_for(".env") == "config"
    # unknown extension falls through to config (safe default, never crashes)
    assert transform._lang_for("README.unknownext") == "config"
    # case-insensitive: manifest names are lowercased before lookup
    assert transform._lang_for("POM.XML") == "java"
    assert transform._lang_for("REQUIREMENTS.TXT") == "python"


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


@pytest.mark.parametrize("name,prefix", [
    ("a.py", "# "), ("a.yml", "# "), ("a.properties", "# "),
    ("a.env", "# "),
    ("a.java", "// "), ("a.kt", "// "), ("a.cpp", "// "),
    ("a.cc", "// "), ("a.cxx", "// "), ("a.h", "// "), ("a.hpp", "// "),
    ("a.sql", "-- "), ("a.pks", "-- "), ("a.pkb", "-- "),
    ("a.trg", "-- "), ("a.vw", "-- "), ("a.func", "-- "),
])
def test_mark_risks_per_ext_comment_style(tmp_path, name, prefix):
    """Every supported extension gets the right inline/block comment prefix."""
    out = tmp_path / "out"
    out.mkdir()
    f = out / name
    f.write_text("BODY\n")
    transform._mark_risks_in_out(
        {"risks": [{"point": name + " manual step", "min_human_step": "x"}]}, out)
    txt = f.read_text()
    assert txt.startswith(prefix + "tmb-uncertain")
    assert "BODY\n" in txt  # body preserved verbatim after the marker block


def test_mark_risks_unknown_ext_not_marked(tmp_path):
    """A risk point naming a file with an extension not in the extraction regex
    is NOT picked up, so the file is left untouched (no marker injected)."""
    out = tmp_path / "out"
    out.mkdir()
    f = out / "weird.xyz"
    f.write_text("BODY\n")
    transform._mark_risks_in_out(
        {"risks": [{"point": "weird.xyz something", "min_human_step": "x"}]}, out)
    assert f.read_text() == "BODY\n"


def test_mark_risks_multiple_risks_same_file_aggregated(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    f = out / "a.sql"
    f.write_text("SELECT 1;\n")
    plan = {"risks": [
        {"point": "a.sql risk one", "min_human_step": "x"},
        {"point": "a.sql risk two", "min_human_step": "y"},
        {"point": "a.sql risk three", "min_human_step": "z"},
    ]}
    marked = transform._mark_risks_in_out(plan, out)
    assert len(marked) == 1
    txt = f.read_text()
    assert "risk one" in txt and "risk two" in txt
    # capped at 4 points (only 3 here, all present)
    assert "risk three" in txt


def test_mark_risks_empty_risks_noop(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    f = out / "a.py"
    f.write_text("x\n")
    assert transform._mark_risks_in_out({}, out) == []
    assert transform._mark_risks_in_out({"risks": []}, out) == []
    assert f.read_text() == "x\n"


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
    # and the same content contract as the serial run (not just the count —
    # a concurrency bug that corrupts writes while keeping the count would
    # otherwise slip through)
    uploader = (out_dir / "out" / "src" / "uploader.py").read_text()
    assert "qcloud_cos" in uploader
    assert "tmb-uncertain" in uploader
    assert (out_dir / "out" / "src" / "keep.py").read_text() == \
        "# this file needs no change\nVALUE = 42\n"
    assert state["verify"]["ok"] is True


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


# --- empty / degenerate plans ---

def test_transform_run_empty_plan_mirrors_only(tmp_path, monkeypatch):
    """A plan with no items, no build_changes, no risks -> just a mirror, no LLM."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "keep.py").write_text("K = 1\n")
    skill = make_skill(src.parent, verify_rc=0)
    plan_obj = {"recipe": "fake-skill", "target": "T", "scope": [],
                "items": [], "build_changes": [], "risks": [], "heal": {}}
    called = []
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: called.append(1) or ("x", None))
    out_dir = tmp_path / "job"
    state = transform.run(src, skill, out_dir, plan_obj, model="x", verbose=False)
    assert called == []
    assert state["changes"] == []
    assert (out_dir / "out" / "keep.py").read_text() == "K = 1\n"
    assert state["verify"]["ok"] is True
    assert state["transformed_files"] == []


def test_transform_run_item_with_empty_path_skipped(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.py").write_text("A = 1\n")
    skill = make_skill(src.parent)
    plan_obj = {"recipe": "fake-skill", "target": "T", "scope": [],
                "items": [
                    {"path": "", "language": "python", "level": "green", "change": "x"},
                    {"path": "a.py", "language": "python", "level": "green", "change": "x"},
                ],
                "build_changes": [], "risks": [], "heal": {}}
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _llm_side_effect(user, tmp_path, tmp_path))
    out_dir = tmp_path / "job"
    state = transform.run(src, skill, out_dir, plan_obj, model="x", verbose=False)
    paths = {c["path"] for c in state["changes"]}
    assert "a.py" in paths
    assert "" not in paths


def test_transform_run_build_change_with_empty_file_skipped(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.py").write_text("A = 1\n")
    skill = make_skill(src.parent)
    plan_obj = {"recipe": "fake-skill", "target": "T", "scope": [],
                "items": [{"path": "a.py", "language": "python", "level": "green", "change": "x"}],
                "build_changes": [{"file": "", "change": "nope"}],
                "risks": [], "heal": {}}
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _llm_side_effect(user, tmp_path, tmp_path))
    out_dir = tmp_path / "job"
    state = transform.run(src, skill, out_dir, plan_obj, model="x", verbose=False)
    assert "" not in {c["path"] for c in state["changes"]}


# --- red items (explicit level="red") ---

def test_transform_run_red_item_marked_and_llm_called(tmp_project, tmp_path, monkeypatch):
    """A plan item with level=red is still rewritten by the LLM (red marking is
    advisory), and the _mark_risks_in_out pass also runs independently."""
    skill = make_skill(tmp_project.parent)
    plan_obj = make_plan(tmp_project)
    plan_obj["items"].append(
        {"path": "src/keep.py", "language": "python", "obj_type": "file",
         "level": "red", "change": "manual review needed"})
    out_dir = tmp_path / "job"
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _llm_side_effect(user, tmp_path, out_dir))
    state = transform.run(tmp_project, skill, out_dir, plan_obj,
                          model="x", verbose=False)
    # keep.py was LLM-rewritten because level != blue — and the rewrite actually
    # landed (the qcloud_cos migration content from the mock), not just "anything
    # different from the original"
    keep_txt = (out_dir / "out" / "src" / "keep.py").read_text()
    assert keep_txt != "# this file needs no change\nVALUE = 42\n"
    assert "qcloud_cos" in keep_txt
    keep_levels = {c["level"] for c in state["changes"] if c["path"] == "src/keep.py"}
    assert "red" in keep_levels


# --- heal loop edge cases ---

def test_transform_run_heal_no_file_matched_stops(tmp_project, tmp_path, monkeypatch):
    """Build fails but the error log names no transformed file -> heal stops early
    with a 'no transformed file matched' note (no infinite loop)."""
    skill = make_skill(tmp_project.parent)
    plan_obj = make_plan(tmp_project)
    plan_obj["heal"] = {"build": "python3 -c 'import sys; sys.exit(1)'", "rounds": 3}
    out_dir = tmp_path / "job"

    def unrelated_build(cmd, cwd=None):
        # error output that mentions NONE of the transformed file paths
        return 1, "Error: something broke in a mystery module at line 42"

    monkeypatch.setattr(transform, "_run_shell", unrelated_build)
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _llm_side_effect(user, tmp_path, out_dir))
    state = transform.run(tmp_project, skill, out_dir, plan_obj,
                          heal_rounds=3, model="x", verbose=False)
    # only one round attempted, then it gave up
    rounds_run = [h for h in state["heal_log"] if h.get("round")]
    assert rounds_run[0]["passed"] is False
    assert any(h.get("note") and "no transformed file matched" in h["note"]
               for h in state["heal_log"])
    # no change marked healed
    assert not any(c["healed"] for c in state["changes"])


def test_transform_run_heal_passes_first_round(tmp_project, tmp_path, monkeypatch):
    """Build already passes on round 1 -> heal logs passed=True and stops."""
    skill = make_skill(tmp_project.parent)
    plan_obj = make_plan(tmp_project)
    plan_obj["heal"] = {"build": "true", "rounds": 3}
    out_dir = tmp_path / "job"
    monkeypatch.setattr(transform, "_run_shell", lambda cmd, cwd=None: (0, "ok"))
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _llm_side_effect(user, tmp_path, out_dir))
    state = transform.run(tmp_project, skill, out_dir, plan_obj,
                          heal_rounds=3, model="x", verbose=False)
    assert state["heal_log"][-1]["passed"] is True
    assert len([h for h in state["heal_log"] if h.get("round")]) == 1


def test_transform_run_heal_disabled_when_rounds_zero(tmp_project, tmp_path, monkeypatch):
    skill = make_skill(tmp_project.parent)
    plan_obj = make_plan(tmp_project)
    plan_obj["heal"] = {"build": "python3 -c 'exit 1'", "rounds": 0}
    out_dir = tmp_path / "job"
    ran = {"n": 0}
    monkeypatch.setattr(transform, "_run_shell",
                        lambda cmd, cwd=None: ran.__setitem__("n", ran["n"] + 1) or (1, "x"))
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _llm_side_effect(user, tmp_path, out_dir))
    state = transform.run(tmp_project, skill, out_dir, plan_obj,
                          model="x", verbose=False)
    assert ran["n"] == 0           # build never run when rounds=0
    assert state["heal_log"] == []


# --- _global_conventions ---

def test_global_conventions_lists_build_changes():
    plan = {"build_changes": [
        {"file": "requirements.txt", "change": "boto3 -> qcloud_cos", "risk": "low"},
        {"file": "pom.xml", "change": "add cos sdk", "risk": "med"},
    ]}
    skill = {"id": "aws-sdk-to-tencent", "fm": {"target": "Tencent Cloud"}}
    txt = transform._global_conventions(plan, skill)
    assert "Target: Tencent Cloud" in txt
    assert "ap-guangzhou" in txt
    assert "requirements.txt: boto3 -> qcloud_cos" in txt
    assert "pom.xml: add cos sdk" in txt
    # the onprem self-hosted-endpoint warning is NOT added for non-onprem skills
    assert "self-hosted endpoints" not in txt


def test_global_conventions_onprem_self_hosted_warning():
    plan = {"build_changes": []}
    skill = {"id": "onprem-to-tencent", "fm": {"target": "Tencent Cloud"}}
    txt = transform._global_conventions(plan, skill)
    assert "self-hosted endpoints" in txt
    assert "localhost" in txt and "127.0.0.1" in txt


# --- _spec_for ---

def test_spec_for_build_and_item():
    plan = {"build_changes": [{"file": "requirements.txt", "change": "build-spec"}],
            "items": [{"path": "a.py", "change": "item-spec"}]}
    assert transform._spec_for(plan, "requirements.txt") == "build-spec"
    assert transform._spec_for(plan, "a.py") == "item-spec"
    assert transform._spec_for(plan, "unknown") == ""


# --- _run_verify edge: verify.py blows up ---

def test_run_verify_subprocess_exception(tmp_path, monkeypatch):
    skill = make_skill(tmp_path, verify_rc=0)
    def boom(*a, **kw):
        raise RuntimeError("exploded")
    monkeypatch.setattr("tmb.transform.subprocess.run", boom)
    res = transform._run_verify(skill, tmp_path / "out")
    assert res["ok"] is False
    assert "exploded" in res["output"]


# --- apply: blue files are not copied back to source ---

def test_transform_apply_skips_blue_files(tmp_path, monkeypatch):
    """--apply must only copy non-blue changes back to source; blue files are
    left exactly as they were (they were never transformed)."""
    src = tmp_path / "src"
    (src / "sub").mkdir(parents=True)
    (src / "sub" / "green.py").write_text("import boto3\nOLD = 1\n")
    (src / "sub" / "blue.py").write_text("BLUE_ORIGINAL = 1\n")
    skill = make_skill(src.parent)
    plan_obj = {"recipe": "fake-skill", "target": "T", "scope": [],
                "items": [
                    {"path": "sub/green.py", "language": "python", "level": "green", "change": "x"},
                    {"path": "sub/blue.py", "language": "python", "level": "blue", "change": ""},
                ],
                "build_changes": [], "risks": [], "heal": {}}
    monkeypatch.setattr("tmb.fsutil.BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: ("# migrated\nfrom qcloud_cos import CosS3Client\nNEW = 2\n",
                                                   {"prompt_tokens": 1, "completion_tokens": 1}))
    out_dir = tmp_path / "job"
    state = transform.run(src, skill, out_dir, plan_obj,
                          apply=True, model="x", verbose=False)
    assert state["applied"] is True
    # green applied
    assert "qcloud_cos" in (src / "sub" / "green.py").read_text()
    # blue untouched (verbatim original preserved)
    assert (src / "sub" / "blue.py").read_text() == "BLUE_ORIGINAL = 1\n"
