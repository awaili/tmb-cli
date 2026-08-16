"""Offline end-to-end: run the real `bin/tmb` binary against a fake gateway.

No real LLM, no real network: a threaded OpenAI-compatible HTTP server on a
random local port answers each phase with canned content. Exercises the full
argparse -> assess -> plan -> transform -> verify -> report pipeline and the
restore path through subprocesses.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent.parent
TMB = REPO / "bin" / "tmb"

ASSESS_MD = """
## Project snapshot
- 2 Python files, 1 manifest
## Compatibility grading
- green: src/uploader.py
## Risk profile
- high: IAM parity
## Migration recommendation
- migrate to Tencent Cloud SDK
"""

TESTPLAN_MD = """
## Build verification
- python -m compileall -q .
## Automated tests
- unit tests for upload/download
## Regression checkpoints
- same object round-trips
## Smoke checklist
- put/get/delete a scratch object
## Rollback plan
- keep the old SDK pinned until smoke passes
"""

TRANSFORM_PY = (
    "from qcloud_cos import CosS3Client\n"
    "import os\n"
    "\n"
    "REGION = os.environ.get(\"COS_REGION\", \"ap-guangzhou\")\n"
    "\n"
    "def upload(client, bucket, key, data):\n"
    "    return client.put_object(Bucket=bucket, Key=key, Body=data)\n"
    "\n"
    "def download(client, bucket, key):\n"
    "    return client.get_object(Bucket=bucket, Key=key)\n"
)

REPORT_MD = """
## Overview
Migrated demo project to Tencent Cloud SDK.
## Change list
- [green] src/uploader.py
- [green] requirements.txt
"""

PLAN_JSON = json.dumps({
    "recipe": "aws-sdk-to-tencent",
    "target": "Tencent Cloud SDK + TencentDB",
    "scope": ["application"],
    "strategy": "switch deps, rewrite SDK calls, add tests",
    "order": ["deps", "source", "tests"],
    "build_changes": [
        {"file": "requirements.txt", "change": "replace boto3 with qcloud_cos", "risk": "low"},
    ],
    "items": [
        {"path": "src/uploader.py", "language": "python", "obj_type": "file",
         "scope": "application", "level": "green",
         "change": "replace boto3 S3 with qcloud_cos CosS3Client"},
        {"path": "src/keep.py", "language": "python", "obj_type": "file",
         "scope": "application", "level": "blue", "change": "no change"},
        {"path": "requirements.txt", "language": "python", "obj_type": "build",
         "scope": "build", "level": "green", "change": "switch deps"},
    ],
    "risks": [
        {"severity": "high",
         "point": "src/uploader.py IAM policy parity needs manual review",
         "min_human_step": "compare policies"},
    ],
    "heal": {},
})

DEFAULT_REPLIES = {
    "assess": ASSESS_MD,
    "plan": PLAN_JSON,
    "testplan": TESTPLAN_MD,
    "transform": TRANSFORM_PY,
    "report": REPORT_MD,
}


def run_cli(gw, tmp_path, *args, home=None, model="fake-model"):
    """Run the real tmb binary against the fake gateway in an isolated HOME.

    model=None leaves TMB_MODEL unset so the persisted config file is what
    `config get` reports (env overrides file otherwise).
    """
    env = dict(os.environ)
    env["HOME"] = str(home or tmp_path / "home")
    env["TMB_ENDPOINT"] = gw.endpoint()
    if model is not None:
        env["TMB_MODEL"] = model
    return subprocess.run([sys.executable, str(TMB), *args],
                          capture_output=True, text=True, timeout=240,
                          cwd=str(tmp_path), env=env)


@pytest.fixture()
def demo(tmp_path):
    p = tmp_path / "demo"
    (p / "src").mkdir(parents=True)
    (p / "src" / "uploader.py").write_text(
        "import boto3\n"
        "\n"
        "def upload(client, bucket, key, data):\n"
        "    return client.put_object(Bucket=bucket, Key=key, Body=data)\n"
        "\n"
        "def download(client, bucket, key):\n"
        "    return client.get_object(Bucket=bucket, Key=key)\n")
    (p / "src" / "keep.py").write_text("VALUE = 42\n")
    (p / "requirements.txt").write_text("boto3==1.26.0\n")
    (p / "README.md").write_text("# demo\n")
    return p


# --- lightweight commands ---

def test_models_lists_fake_models(make_gateway, tmp_path):
    gw = make_gateway(models=("fake-model", "second-model"))
    r = run_cli(gw, tmp_path, "models")
    assert r.returncode == 0
    assert "fake-model" in r.stdout
    assert "second-model" in r.stdout
    assert "(current)" in r.stdout  # TMB_MODEL=fake-model


def test_skills_list_through_binary(make_gateway, tmp_path):
    gw = make_gateway()
    r = run_cli(gw, tmp_path, "skills", "list")
    assert r.returncode == 0
    assert "aws-sdk-to-tencent" in r.stdout


def test_config_roundtrip_through_binary(make_gateway, tmp_path):
    gw = make_gateway()
    r = run_cli(gw, tmp_path, "config", "set", "model", "persisted")
    assert r.returncode == 0
    # no TMB_MODEL env -> the persisted file value is what get reports
    r = run_cli(gw, tmp_path, "config", "get", "model", model=None)
    assert r.returncode == 0 and "persisted" in r.stdout


def test_unknown_skill(make_gateway, tmp_path, demo):
    gw = make_gateway()
    r = run_cli(gw, tmp_path, "run", str(demo), "-r", "nope", "-o", str(tmp_path / "out"))
    assert r.returncode == 1
    assert "unknown skill/recipe" in r.stderr


# --- full run pipeline ---

def test_run_python_demo_full(make_gateway, tmp_path, demo):
    gw = make_gateway(DEFAULT_REPLIES)
    out = tmp_path / "out"
    r = run_cli(gw, tmp_path, "run", str(demo), "-r", "aws-sdk-to-tencent", "-o", str(out))
    assert r.returncode == 0, r.stderr[-800:]

    # A. deliverables
    for f in ("overview.md", "plan.json", "plan.md", "test-plan.md",
              "transform.json", "report.md"):
        assert (out / f).exists(), f

    # B. plan.json is the canned one, written verbatim
    plan = json.loads((out / "plan.json").read_text())
    assert plan["recipe"] == "aws-sdk-to-tencent"

    # C. doc sections
    assert "## Project snapshot" in (out / "overview.md").read_text()
    assert "## Build verification" in (out / "test-plan.md").read_text()
    assert "## Overview" in (out / "report.md").read_text()
    assert "## Items" in (out / "plan.md").read_text()

    # D. transform state
    st = json.loads((out / "transform.json").read_text())
    assert st["verify"]["ok"] is True
    assert st["applied"] is False
    assert any(c["path"] == "src/uploader.py" and c["level"] == "green"
               for c in st["changes"])

    # E. out tree: target markers in, source markers gone
    txt = (out / "out" / "src" / "uploader.py").read_text()
    assert "qcloud_cos" in txt and "boto3" not in txt
    assert "ap-guangzhou" in txt
    assert "tmb-uncertain" in txt            # red risk marker prepended
    # blue item mirrored verbatim
    assert "VALUE = 42" in (out / "out" / "src" / "keep.py").read_text()

    # F. gateway saw every phase exactly once, in order
    phases = []
    for req in gw.calls:
        if not req.get("messages"):
            continue
        user = next(m["content"] for m in req["messages"] if m["role"] == "user")
        from conftest import detect_phase
        phases.append(detect_phase(user))
    assert phases == ["assess", "plan", "testplan",
                      "transform", "transform", "transform", "report"]


def test_run_agent_mode(make_gateway, tmp_path, demo):
    """--agent: the agent loop's chat_tools request gets an empty tool_calls
    reply, so the agent stops immediately and the verify gate still runs."""
    gw = make_gateway(DEFAULT_REPLIES)
    out = tmp_path / "out"
    r = run_cli(gw, tmp_path, "run", str(demo), "-r", "aws-sdk-to-tencent",
                "-o", str(out), "--agent", "--max-steps", "5")
    assert r.returncode == 0, r.stderr[-800:]
    st = json.loads((out / "transform.json").read_text())
    assert st["verify"]["ok"] is True
    assert st["agent"]["hit_max"] is False
    assert (out / "agent_transcript.json").exists()


def test_run_plan_parse_error(make_gateway, tmp_path, demo):
    replies = dict(DEFAULT_REPLIES)
    replies["plan"] = "this is definitely not json"
    gw = make_gateway(replies)
    r = run_cli(gw, tmp_path, "run", str(demo), "-r", "aws-sdk-to-tencent",
                "-o", str(tmp_path / "out"))
    assert r.returncode == 1
    assert "plan parse error" in r.stderr


# --- apply + restore round-trip ---

def test_run_apply_then_restore(make_gateway, tmp_path, demo):
    gw = make_gateway(DEFAULT_REPLIES)
    out = tmp_path / "out"

    before = (demo / "src" / "uploader.py").read_text()
    assert "boto3" in before

    r = run_cli(gw, tmp_path, "run", str(demo), "-r", "aws-sdk-to-tencent",
                "-o", str(out), "--apply", "--yes")
    assert r.returncode == 0, r.stderr[-800:]

    # applied back to source
    after = (demo / "src" / "uploader.py").read_text()
    assert "qcloud_cos" in after and "boto3" not in after
    st = json.loads((out / "transform.json").read_text())
    assert st["applied"] is True
    assert st.get("backup")

    # restore from the recorded backup
    r = run_cli(gw, tmp_path, "restore", "--job", str(out))
    assert r.returncode == 0, r.stderr[-800:]
    assert (demo / "src" / "uploader.py").read_text() == before
