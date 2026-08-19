"""tmb.plan: render_plan_md + run (with mocked LLM)."""
import json

import pytest

from tmb import plan


SAMPLE_PLAN = {
    "recipe": "aws-sdk-to-tencent",
    "target": "Tencent Cloud SDK + TencentDB",
    "scope": ["application"],
    "strategy": "switch deps first",
    "order": ["deps", "source", "tests"],
    "build_changes": [
        {"file": "requirements.txt", "change": "boto3 -> qcloud_cos", "risk": "low"},
    ],
    "items": [
        {"path": "uploader.py", "language": "python", "level": "green", "change": "rewrite"},
    ],
    "risks": [
        {"severity": "high", "point": "IAM parity manual", "min_human_step": "review"},
    ],
    "heal": {"build": "python -m compileall -q .", "rounds": 2},
}


# --- render_plan_md ---

def test_render_plan_md_full():
    md = plan.render_plan_md(SAMPLE_PLAN)
    assert "# Migration plan — aws-sdk-to-tencent" in md
    assert "**Target:** Tencent Cloud SDK + TencentDB" in md
    assert "**Scope:** application" in md
    assert "**Order:** deps ➜ source ➜ tests" in md
    assert "## Build / dependency / connection changes" in md
    assert "requirements.txt" in md
    assert "## Items" in md
    # full row including the trailing empty risk cell (SAMPLE_PLAN's item has no
    # `risk` key) — a prefix-only check would still pass if the risk column were
    # dropped from the renderer.
    assert "| green | `uploader.py` | python | rewrite |  |" in md
    assert "## Risks (red — manual)" in md
    assert "IAM parity manual" in md
    assert "## Heal config" in md


def test_render_plan_md_empty_plan_ok():
    md = plan.render_plan_md({})
    assert "# Migration plan — " in md
    for section in ("## Build", "## Items", "## Risks", "## Heal"):
        assert section not in md


def test_render_plan_md_creates_and_services():
    md = plan.render_plan_md({
        "recipe": "containerize-tencent", "target": "TKE+TCR", "scope": ["application"],
        "creates": [
            {"kind": "containerfile", "path": "Dockerfile", "language": "dockerfile",
             "change": "multi-stage maven", "risk": "low"},
            {"kind": "k8s-manifest", "path": "k8s/deployment.yaml", "language": "yaml",
             "change": "Deployment+Service", "risk": "med"},
        ],
        "services": [
            {"name": "order-svc", "source_roots": ["src/main/java/com/x"],
             "db_owner": "orders", "contracts": ["order-svc.openapi.yaml"],
             "depends_on": ["billing-svc"]},
        ],
    })
    assert "## Creates (net-new files)" in md
    assert "Dockerfile" in md and "containerfile" in md
    assert "## Services (decomposition)" in md
    assert "order-svc" in md and "billing-svc" in md


# --- plan.run with mocked LLM ---

def test_plan_run_writes_deliverables(tmp_project, tmp_path, monkeypatch):
    skill = {"id": "aws-sdk-to-tencent",
             "fm": {"recipe": "aws-sdk-to-tencent", "target": "T", "languages": ["python"],
                    "domain_guide": "domains/python.md"}}

    plan_json = json.dumps(SAMPLE_PLAN)
    testplan_md = "## Build verification\n\ncmd\n\n## Automated tests\n\nx\n"

    # Route by call order (1st=plan, 2nd=testplan) so the fake doesn't depend on
    # a substring of the filled prompt that could appear in either phase.
    calls = []

    def fake_ask(system, user, **kw):
        calls.append(user)
        if len(calls) == 2:  # test-plan phase
            return testplan_md, {"prompt_tokens": 1, "completion_tokens": 2}
        return plan_json, {"prompt_tokens": 3, "completion_tokens": 4}

    monkeypatch.setattr("tmb.plan.llm.ask", fake_ask)

    overview = "# Overview\n"
    out_dir = tmp_path / "out"
    out_dir.mkdir(parents=True)   # the CLI creates the job dir before plan.run
    p, usage = plan.run(tmp_project, skill, out_dir, overview, model="x", verbose=False)

    assert p["recipe"] == "aws-sdk-to-tencent"
    assert usage["prompt_tokens"] == 3
    assert (out_dir / "plan.json").exists()
    assert (out_dir / "plan.md").exists()
    assert (out_dir / "test-plan.md").read_text() == testplan_md
    # plan.md is the local render, not LLM output
    assert "## Items" in (out_dir / "plan.md").read_text()
    # the plan prompt actually carried the file list and overview (not just a
    # blindly-returned canned reply), and plan.json was persisted verbatim
    assert "uploader.py" in calls[0]            # FILE_LIST injected
    assert "# Overview" in calls[0]             # OVERVIEW injected
    assert json.loads((out_dir / "plan.json").read_text())["recipe"] == "aws-sdk-to-tencent"


def test_plan_run_invalid_json_raises(tmp_project, tmp_path, monkeypatch):
    skill = {"id": "s", "fm": {"recipe": "s", "target": "T", "languages": ["python"],
                               "domain_guide": "domains/python.md"}}
    monkeypatch.setattr("tmb.plan.llm.ask",
                        lambda system, user, **kw: ("not json at all", None))
    with pytest.raises(ValueError):
        plan.run(tmp_project, skill, tmp_path / "out", "# ov", model="x")
