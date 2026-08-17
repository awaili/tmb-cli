"""tmb.report: report.run (mocked LLM) + _scan_uncertain marker scan."""
import json

from tmb import report


def make_job(tmp_path, *, with_transform=True, out_files=None, verify_ok=True):
    job = tmp_path / "job"
    job.mkdir()
    (job / "plan.json").write_text(json.dumps({
        "recipe": "aws-sdk-to-tencent", "target": "Tencent Cloud SDK",
        "scope": ["application"], "strategy": "switch deps",
        "build_changes": [{"file": "requirements.txt", "change": "boto3->qcloud_cos", "risk": "low"}],
        "items": [{"path": "src/up.py", "language": "python", "level": "green", "change": "rewrite"}],
        "risks": [{"severity": "high", "point": "IAM parity", "min_human_step": "review"}],
        "heal": {"build": "python -m compileall -q .", "rounds": 1},
    }))
    if with_transform:
        state = {
            "src_root": str(tmp_path / "src"),
            "out_root": str(job / "out"),
            "changes": [
                {"path": "src/up.py", "language": "python", "level": "green",
                 "plus": 5, "minus": 2, "healed": True, "heal_rounds": 1},
                {"path": "requirements.txt", "language": "python", "level": "green",
                 "plus": 1, "minus": 1, "healed": False, "heal_rounds": 0},
            ],
            "heal_log": [{"round": 1, "passed": True}],
            "verify": {"ok": verify_ok, "output": "no residual", "skipped": False},
            "usage": {"in": 12, "out": 34},
            "applied": False,
        }
        (job / "transform.json").write_text(json.dumps(state))
    out = job / "out"
    out.mkdir(exist_ok=True)
    for rel, txt in (out_files or {}).items():
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt)
    return job


# --- _scan_uncertain ---

def test_scan_uncertain_finds_markers(tmp_path):
    job = make_job(tmp_path, out_files={
        "src/up.py": "# tmb-uncertain: IAM parity needs manual review\nimport qcloud_cos\n",
        "src/keep.py": "VALUE = 42\n",  # no marker
        "sql/run.sql": "-- tmb-uncertain: NVL has no direct equivalent\nSELECT 1;\n",
    })
    hits = report._scan_uncertain(job / "out", job)
    joined = "\n".join(hits)
    assert any("src/up.py" in h for h in hits)
    assert any("sql/run.sql" in h for h in hits)
    assert "keep.py" not in joined
    # the captured text is the comment payload (after the colon)
    assert "IAM parity" in joined


def test_scan_uncertain_empty_when_none(tmp_path):
    job = make_job(tmp_path, out_files={"a.py": "x = 1\n"})
    assert report._scan_uncertain(job / "out", job) == []


def test_scan_uncertain_missing_out_root_falls_back_to_job_out(tmp_path):
    job = make_job(tmp_path, out_files={"a.py": "# tmb-uncertain: hmm\n"})
    # pass out_root=None -> falls back to job/out
    hits = report._scan_uncertain(None, job)
    assert hits and "a.py" in hits[0]


def test_scan_uncertain_no_out_root_no_job_out(tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    # neither out_root nor job/out exist
    assert report._scan_uncertain(None, job) == []


# --- report.run (mocked LLM) ---

def test_report_run_writes_report_md(tmp_path, monkeypatch):
    job = make_job(tmp_path, out_files={
        "src/up.py": "# tmb-uncertain: IAM manual\nimport qcloud_cos\n"})
    captured = {}

    def fake_ask(system, user, **kw):
        captured["user"] = user
        return "## Overview\nMigrated demo.\n## Change list\n- [green] src/up.py\n", \
            {"prompt_tokens": 1, "completion_tokens": 2}

    monkeypatch.setattr("tmb.report.llm.ask", fake_ask)
    content = report.run(job, model="x", verbose=False)
    assert "## Overview" in content
    md = (job / "report.md").read_text()
    assert md == content
    # the prompt is fed the changes, stats, verify result, and uncertain scan
    assert "src/up.py" in captured["user"]
    assert "verify=PASS" in captured["user"]  # verify_ok=True in the fixture
    assert "IAM manual" in captured["user"]  # uncertain scan injected
    assert "applied=False" in captured["user"]


def test_report_run_includes_heal_errors(tmp_path, monkeypatch):
    job = make_job(tmp_path)
    # rewrite transform.json so the last heal round failed with errors
    st = json.loads((job / "transform.json").read_text())
    st["heal_log"] = [{"round": 2, "passed": False, "errors": "SyntaxError: bad token"}]
    (job / "transform.json").write_text(json.dumps(st))
    captured = {}

    def fake_ask(system, user, **kw):
        captured["user"] = user
        return "## Overview\n", {"prompt_tokens": 1, "completion_tokens": 1}

    monkeypatch.setattr("tmb.report.llm.ask", fake_ask)
    report.run(job, model="x", verbose=False)
    assert "SyntaxError: bad token" in captured["user"]
    assert "passed=False" in captured["user"]


def test_report_run_without_transform_state(tmp_path, monkeypatch):
    """A job with only plan.json (no transform.json) still produces a report."""
    job = make_job(tmp_path, with_transform=False)
    monkeypatch.setattr("tmb.report.llm.ask",
                        lambda system, user, **kw: ("## Overview\nnothing run\n", None))
    report.run(job, model="x", verbose=False)
    assert (job / "report.md").read_text() == "## Overview\nnothing run\n"