"""tmb.cli: argparse surface + command dispatch (no real gateway)."""
import io
import json
import urllib.error
import urllib.request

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


def test_parser_requires_recipe_on_phases():
    for cmd in ("assess", "plan", "run"):
        with pytest.raises(SystemExit):
            cli.build_parser().parse_args([cmd, "path"])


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
    assert "[java,python,cpp]" in out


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
    cli.main(["config", "use", "tokenhub"])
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
