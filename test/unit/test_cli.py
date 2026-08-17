"""tmb.cli: argparse surface + command dispatch (no real gateway)."""
import argparse
import io
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from tmb import cli, config


# --- argparse surface ---

def test_parser_has_all_subcommands():
    parser = cli.build_parser()
    names = set()
    for a in parser._actions:
        if hasattr(a, "choices") and a.choices:
            names |= set(a.choices)
    assert {"models", "skills", "config", "assess", "plan", "transform",
            "run", "report", "restore", "resume"} <= names


def test_parser_requires_recipe_on_phases(capsys):
    for cmd in ("assess", "plan", "run"):
        with pytest.raises(SystemExit) as e:
            cli.build_parser().parse_args([cmd, "path"])
        # argparse rejection (code 2) specifically naming --recipe, not just any
        # SystemExit that a different required-arg change could trigger
        assert e.value.code == 2
        assert "recipe" in capsys.readouterr().err.lower()


def test_help_exits_zero():
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    assert e.value.code == 0


def test_no_args_exits_2():
    with pytest.raises(SystemExit) as e:
        cli.main([])
    assert e.value.code == 2


def test_parse_config_args():
    args = cli.build_parser().parse_args(["config", "set", "model", "x"])
    assert args.action == "set" and args.key == "model" and args.value == "x"


# --- skills commands ---

def test_cmd_skills_list(capsys):
    rc = cli.main(["skills", "list"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "aws-sdk-to-tencent" in out
    assert "[java,python,cpp,go,javascript,csharp,php,ruby]" in out


def test_cmd_skills_show(capsys):
    rc = cli.main(["skills", "show", "mysql-to-tdsql-pg"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "mysql-to-tdsql-pg" in out
    assert "TDSQL for PostgreSQL" in out


def test_cmd_skills_show_missing(capsys):
    rc = cli.main(["skills", "show", "nope"])
    assert rc == 1
    assert "skill not found" in capsys.readouterr().err


# --- config commands ---

def test_cmd_config_set_get(cfg_isolated, capsys):
    rc = cli.main(["config", "set", "model", "cfg-model"])
    assert rc == 0
    assert config.get("model") == "cfg-model"
    capsys.readouterr()
    rc = cli.main(["config", "get", "model"])
    assert rc == 0
    assert "cfg-model" in capsys.readouterr().out


def test_cmd_config_get_all(cfg_isolated, capsys):
    cli.main(["config", "set", "api_key", "secret"])
    rc = cli.main(["config", "get"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "api_key = secret" in out


def test_cmd_config_set_missing_value(cfg_isolated, capsys):
    rc = cli.main(["config", "set", "model"])
    assert rc == 1
    assert "usage" in capsys.readouterr().err


def test_parse_config_use_args():
    args = cli.build_parser().parse_args(["config", "use", "tokenhub"])
    assert args.action == "use" and args.key == "tokenhub"


def test_cmd_config_use_tokenhub_switches(cfg_isolated, capsys):
    rc = cli.main(["config", "use", "tokenhub"])
    assert rc == 0
    assert config.get("endpoint") == "https://tokenhub.tencentcloudmaas.com/v1"
    assert config.get("model") == "glm-5.3"
    assert "tokenhub" in capsys.readouterr().out


def test_cmd_config_use_preserves_api_key(cfg_isolated, capsys):
    cli.main(["config", "set", "api_key", "sk-x"])
    capsys.readouterr()
    cli.main(["config", "use", "tokenhub"])
    out = capsys.readouterr().out
    # api_key is set -> the "no api_key set" warning must NOT fire (the negative
    # case is tested in test_cmd_config_use_tokenhub_warns_no_apikey)
    assert "no api_key set" not in out
    assert config.get("api_key") == "sk-x"
    cli.main(["config", "use", "local"])
    assert config.get("api_key") == "sk-x"
    assert config.get("endpoint") == "http://127.0.0.1:11434/v1"


def test_cmd_config_use_unknown_preset(cfg_isolated, capsys):
    rc = cli.main(["config", "use", "bogus"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "usage" in err and "tokenhub" in err  # lists known presets


def test_cmd_config_use_no_arg_lists_presets(cfg_isolated, capsys):
    rc = cli.main(["config", "use"])
    assert rc == 0
    err = capsys.readouterr().err
    assert "local" in err and "tokenhub" in err


def test_cmd_config_use_tokenhub_warns_no_apikey(cfg_isolated, capsys):
    rc = cli.main(["config", "use", "tokenhub"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "api_key" in out  # reminds user to set the key


# --- models command (mocked gateway) ---

def test_cmd_models(cfg_isolated, capsys, monkeypatch):
    def fake_urlopen(req, **kw):
        return io.BytesIO(json.dumps({"data": [
            {"id": "glm-5.2:cloud"}, {"id": "qwen3.5:cloud"}]}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    config.set_kv("model", "glm-5.2:cloud")
    rc = cli.main(["models"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "glm-5.2:cloud" in out and "(current)" in out
    assert "qwen3.5:cloud" in out


def test_cmd_models_gateway_down(cfg_isolated, capsys, monkeypatch):
    def boom(req, **kw):
        raise urllib.error.URLError("refused")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    rc = cli.main(["models"])
    assert rc == 1
    assert "failed to reach gateway" in capsys.readouterr().err


def test_cmd_models_sends_bearer_when_apikey_set(cfg_isolated, capsys, monkeypatch):
    """TokenHub's GET /v1/models requires Authorization — verify the header is sent."""
    captured = {}

    def fake_urlopen(req, **kw):
        captured["req"] = req
        return io.BytesIO(json.dumps({"data": [{"id": "glm-5.3"}]}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    cli.main(["config", "set", "api_key", "sk-tokenhub"])
    cli.main(["config", "use", "tokenhub"])
    cli.main(["models"])
    auth = captured["req"].headers.get("Authorization")
    assert auth == "Bearer sk-tokenhub"


def test_cmd_models_no_bearer_without_apikey(cfg_isolated, capsys, monkeypatch):
    captured = {}

    def fake_urlopen(req, **kw):
        captured["req"] = req
        return io.BytesIO(json.dumps({"data": []}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    cli.main(["models"])  # default local preset, no api_key
    assert "Authorization" not in captured["req"].headers


# --- plan command error paths ---

def test_cmd_plan_unknown_skill(capsys):
    rc = cli.main(["plan", ".", "-r", "does-not-exist", "-o", "/tmp/nope"])
    assert rc == 1
    assert "unknown skill/recipe" in capsys.readouterr().err


def test_cmd_plan_llm_error(tmp_path, capsys, monkeypatch):
    from tmb.llm import LLMError
    (tmp_path / "x.py").write_text("import boto3\n")
    out = tmp_path / "job"
    out.mkdir()
    (out / "overview.md").write_text("# overview\n")  # skip assess
    monkeypatch.setattr("tmb.plan.llm.ask",
                        lambda s, u, **kw: (_ for _ in ()).throw(LLMError("boom")))
    rc = cli.main(["plan", str(tmp_path), "-r", "aws-sdk-to-tencent", "-o", str(out)])
    assert rc == 1
    assert "LLM error: boom" in capsys.readouterr().err


def test_cmd_plan_parse_error(tmp_path, capsys, monkeypatch):
    (tmp_path / "x.py").write_text("import boto3\n")
    out = tmp_path / "job"
    out.mkdir()
    (out / "overview.md").write_text("# overview\n")
    monkeypatch.setattr("tmb.plan.llm.ask",
                        lambda s, u, **kw: ("this is not json", None))
    rc = cli.main(["plan", str(tmp_path), "-r", "aws-sdk-to-tencent", "-o", str(out)])
    assert rc == 1
    assert "plan parse error" in capsys.readouterr().err


# --- main dispatch ---

def test_main_dispatch_skills(capsys):
    assert cli.main(["skills", "list"]) == 0
    assert "aws-sdk-to-tencent" in capsys.readouterr().out


def test_cmd_transform_no_job(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no .tmb/out -> latest_job() is None
    rc = cli.main(["transform", "."])
    assert rc == 1
    assert "no plan.json found" in capsys.readouterr().err


# --- _confirm_apply ---

def _ns(**kw):
    ns = argparse.Namespace(apply=True, yes=False)
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


def test_confirm_apply_no_apply_flag_returns_true():
    ns = _ns(apply=False)
    assert cli._confirm_apply(ns) is True


def test_confirm_apply_yes_skips_prompt(monkeypatch):
    def boom(*a):
        raise AssertionError("input() should not be called with --yes")
    monkeypatch.setattr("builtins.input", boom)
    ns = _ns(apply=True, yes=True)
    assert cli._confirm_apply(ns) is True


def test_confirm_apply_yes_answer(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda *a: "y")
    ns = _ns(apply=True, yes=False)
    assert cli._confirm_apply(ns) is True


def test_confirm_apply_no_answer_declines(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda *a: "n")
    ns = _ns(apply=True, yes=False)
    assert cli._confirm_apply(ns) is False
    assert "apply declined" in capsys.readouterr().out


def test_confirm_apply_eof_declines(monkeypatch, capsys):
    def boom(*a):
        raise EOFError
    monkeypatch.setattr("builtins.input", boom)
    ns = _ns(apply=True, yes=False)
    assert cli._confirm_apply(ns) is False


# --- _resolve_plan_and_skill ---

def _args_ns(**kw):
    base = dict(path=".", plan=None, job=None, recipe=None, out=None, model=None,
                apply=False, yes=False, agent=False)
    base.update(kw)
    return argparse.Namespace(**base)


def test_resolve_plan_and_skill_explicit_plan(tmp_path, monkeypatch):
    job = tmp_path / "job"
    job.mkdir()
    plan_obj = {"recipe": "aws-sdk-to-tencent", "items": []}
    (job / "plan.json").write_text(json.dumps(plan_obj))
    args = _args_ns(plan=str(job / "plan.json"))
    skill, p, jdir = cli._resolve_plan_and_skill(args)
    assert skill and skill["id"] == "aws-sdk-to-tencent"
    assert p["recipe"] == "aws-sdk-to-tencent"
    assert Path(jdir) == job


def test_resolve_plan_and_skill_missing_plan_file(capsys, tmp_path):
    args = _args_ns(plan=str(tmp_path / "nope.json"))
    assert cli._resolve_plan_and_skill(args) == (None, None, None)
    assert "plan file not found" in capsys.readouterr().err


def test_resolve_plan_and_skill_plan_with_unknown_recipe(capsys, tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    (job / "plan.json").write_text(json.dumps({"recipe": "does-not-exist"}))
    args = _args_ns(plan=str(job / "plan.json"))
    assert cli._resolve_plan_and_skill(args) == (None, None, None)
    assert "unknown skill/recipe" in capsys.readouterr().err


def test_resolve_plan_and_skill_no_job_dir(capsys, tmp_path, monkeypatch):
    # no --plan, no --job, and no .tmb/out under cwd
    monkeypatch.setattr("tmb.cli.fsutil.OUT_DIR", str(tmp_path / "nope"))
    monkeypatch.setattr("tmb.cli.fsutil.latest_job", lambda: None)
    args = _args_ns()
    assert cli._resolve_plan_and_skill(args) == (None, None, None)
    assert "no plan.json found" in capsys.readouterr().err


# --- _resolve_job ---

def test_resolve_job_full_path_with_need(tmp_path, monkeypatch):
    job = tmp_path / "job"
    job.mkdir()
    (job / "transform.json").write_text("{}")
    monkeypatch.setattr("tmb.cli.fsutil.OUT_DIR", str(tmp_path / "out"))
    assert cli._resolve_job(str(job), need="transform.json") == job


def test_resolve_job_timestamp_under_out(tmp_path, monkeypatch):
    base = tmp_path / "out"
    job = base / "20260101-000000"
    job.mkdir(parents=True)
    (job / "transform.json").write_text("{}")
    monkeypatch.setattr("tmb.cli.fsutil.OUT_DIR", str(base))
    assert cli._resolve_job("20260101-000000", need="transform.json") == job


def test_resolve_job_falls_back_to_latest(tmp_path, monkeypatch):
    base = tmp_path / "out"
    job = base / "20260101-000000"
    job.mkdir(parents=True)
    (job / "plan.json").write_text("{}")
    monkeypatch.setattr("tmb.cli.fsutil.OUT_DIR", str(base))
    monkeypatch.setattr("tmb.cli.fsutil.latest_job", lambda: job)
    assert cli._resolve_job(None, need="plan.json") == job


def test_resolve_job_none_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr("tmb.cli.fsutil.OUT_DIR", str(tmp_path / "nope"))
    monkeypatch.setattr("tmb.cli.fsutil.latest_job", lambda: None)
    assert cli._resolve_job(None, need="transform.json") is None


# --- cmd_transform via --plan (happy + verify-fail rc=2) ---

def _write_job(tmp_path, verify_ok=True):
    job = tmp_path / "job"
    job.mkdir()
    plan_obj = {"recipe": "aws-sdk-to-tencent", "target": "T", "scope": [],
                "items": [{"path": "src/up.py", "language": "python",
                           "obj_type": "file", "level": "green", "change": "x"}],
                "build_changes": [], "risks": [], "heal": {}}
    (job / "plan.json").write_text(json.dumps(plan_obj))
    return job


def test_cmd_transform_with_explicit_plan(tmp_path, capsys, monkeypatch):
    job = _write_job(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "up.py").write_text("import boto3\n")
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda s, u, **kw: ("from qcloud_cos import CosS3Client\n", {"prompt_tokens": 1, "completion_tokens": 1}))
    # the aws-sdk-to-tencent skill has a real verify.py (residual-SDK scan) — it
    # runs (not skipped) and passes on the clean qcloud_cos output. cmd_transform
    # ignores -o (job dir comes from --plan's parent), so it's omitted.
    rc = cli.main(["transform", str(tmp_path), "--plan", str(job / "plan.json")])
    assert rc == 0
    out = capsys.readouterr().out
    assert "verify=PASS" in out
    # distinguish "verify ran and passed" from "verify skipped (ok=True)": read
    # the persisted state and the migrated file actually landed in out/.
    st = json.loads((job / "transform.json").read_text())
    assert st["verify"]["skipped"] is False
    assert st["verify"]["ok"] is True
    assert "qcloud_cos" in (job / "out" / "src" / "up.py").read_text()


def test_cmd_transform_verify_fail_returns_rc2(tmp_path, capsys, monkeypatch):
    job = _write_job(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "up.py").write_text("import boto3\n")
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda s, u, **kw: ("from qcloud_cos import CosS3Client\n", {"prompt_tokens": 1, "completion_tokens": 1}))
    # force verify gate to fail (and not be skipped)
    monkeypatch.setattr("tmb.transform._run_verify",
                        lambda skill, out_root, **kw: {"ok": False, "output": "residual boto3", "skipped": False})
    rc = cli.main(["transform", str(tmp_path), "--plan", str(job / "plan.json"),
                   "-o", str(job)])
    assert rc == 2  # verify FAIL -> exit code 2
    err = capsys.readouterr().err
    assert "verification gate FAILED" in err


def test_cmd_transform_llm_error_returns_rc1(tmp_path, capsys, monkeypatch):
    from tmb.llm import LLMError
    job = _write_job(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "up.py").write_text("import boto3\n")
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda s, u, **kw: (_ for _ in ()).throw(LLMError("boom")))
    rc = cli.main(["transform", str(tmp_path), "--plan", str(job / "plan.json"),
                   "-o", str(job)])
    assert rc == 1
    assert "LLM error: boom" in capsys.readouterr().err


# --- restore / report / resume error paths ---

def test_cmd_restore_no_job(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr("tmb.cli.fsutil.OUT_DIR", str(tmp_path / "nope"))
    monkeypatch.setattr("tmb.cli.fsutil.latest_job", lambda: None)
    rc = cli.main(["restore"])
    assert rc == 1
    assert "no transform.json" in capsys.readouterr().err


def test_cmd_restore_no_backup_recorded(capsys, tmp_path, monkeypatch):
    job = tmp_path / "job"
    job.mkdir()
    (job / "transform.json").write_text(json.dumps({"src_root": str(tmp_path)}))
    monkeypatch.setattr("tmb.cli.fsutil.OUT_DIR", str(tmp_path / "out"))
    monkeypatch.setattr("tmb.cli.fsutil.latest_job", lambda: job)
    rc = cli.main(["restore"])
    assert rc == 1
    assert "no backup recorded" in capsys.readouterr().err


def test_cmd_restore_from_backup(tmp_path, capsys, monkeypatch):
    """A job whose transform.json records a real backup dir restores source from it."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "up.py").write_text("MIGRATED\n")  # current (post-apply) state
    backup = tmp_path / "backup"
    backup.mkdir()
    (backup / "up.py").write_text("ORIGINAL\n")
    job = tmp_path / "job"
    job.mkdir()
    (job / "transform.json").write_text(json.dumps(
        {"src_root": str(src), "backup": str(backup)}))
    monkeypatch.setattr("tmb.cli.fsutil.OUT_DIR", str(tmp_path / "out"))
    monkeypatch.setattr("tmb.cli.fsutil.latest_job", lambda: job)
    rc = cli.main(["restore"])
    assert rc == 0
    assert (src / "up.py").read_text() == "ORIGINAL\n"
    assert "restore complete" in capsys.readouterr().out


def test_cmd_report_no_job(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr("tmb.cli.fsutil.OUT_DIR", str(tmp_path / "nope"))
    monkeypatch.setattr("tmb.cli.fsutil.latest_job", lambda: None)
    rc = cli.main(["report"])
    assert rc == 1
    assert "no job found" in capsys.readouterr().err


def test_cmd_report_no_transform_json(capsys, tmp_path, monkeypatch):
    job = tmp_path / "job"
    job.mkdir()
    (job / "plan.json").write_text(json.dumps({"recipe": "aws-sdk-to-tencent"}))
    monkeypatch.setattr("tmb.cli.fsutil.OUT_DIR", str(tmp_path / "out"))
    monkeypatch.setattr("tmb.cli.fsutil.latest_job", lambda: job)
    rc = cli.main(["report"])
    assert rc == 1
    assert "no transform.json" in capsys.readouterr().err


def test_cmd_resume_no_transcript(capsys, tmp_path, monkeypatch):
    job = tmp_path / "job"
    job.mkdir()
    (job / "plan.json").write_text(json.dumps({"recipe": "aws-sdk-to-tencent"}))
    (job / "transform.json").write_text(json.dumps({"src_root": str(tmp_path), "out_root": str(tmp_path)}))
    monkeypatch.setattr("tmb.cli.fsutil.OUT_DIR", str(tmp_path / "out"))
    monkeypatch.setattr("tmb.cli.fsutil.latest_job", lambda: job)
    rc = cli.main(["resume"])
    assert rc == 1
    assert "no agent_transcript.json" in capsys.readouterr().err


# --- skills list empty / models no models advertised ---

def test_cmd_skills_list_empty(capsys, monkeypatch):
    monkeypatch.setattr("tmb.cli.sk_mod.list_skills", lambda: [])
    rc = cli.main(["skills", "list"])
    assert rc == 1
    assert "no skills found" in capsys.readouterr().err


def test_cmd_models_no_models_advertised(cfg_isolated, capsys, monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda req, **kw: io.BytesIO(json.dumps({"data": []}).encode()))
    rc = cli.main(["models"])
    assert rc == 0
    assert "(no models advertised" in capsys.readouterr().out
