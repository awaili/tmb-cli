"""tmb.assess: inventory -> LLM -> overview.md (mocked LLM)."""
import json

from tmb import assess


def test_assess_run_writes_overview_and_returns_scan(tmp_path, monkeypatch):
    p = tmp_path / "proj"
    (p / "src").mkdir(parents=True)
    (p / "src" / "up.py").write_text("import boto3\n")
    (p / "requirements.txt").write_text("boto3==1.26.0\n")
    skill = {"id": "aws-sdk-to-tencent",
             "fm": {"recipe": "aws-sdk-to-tencent", "target": "Tencent Cloud SDK",
                    "languages": ["python"], "domain_guide": "domains/python.md"}}

    captured = {}

    def fake_ask(system, user, **kw):
        captured["user"] = user
        return "## Project snapshot\n- 1 Python file\n## Recommendation\nmigrate\n", \
            {"prompt_tokens": 2, "completion_tokens": 3}

    monkeypatch.setattr("tmb.assess.llm.ask", fake_ask)
    out_dir = tmp_path / "job"
    out_dir.mkdir()
    content, usage, scan = assess.run(p, skill, out_dir, model="x", verbose=False)

    assert "## Project snapshot" in content
    assert usage["prompt_tokens"] == 2
    assert (out_dir / "overview.md").read_text() == content
    # the scan is returned to callers (plan phase) and fed into the prompt
    assert scan["inventory"]["total_files"] == 1
    assert '"total_files"' in captured["user"]          # inventory JSON injected
    assert "boto3==1.26.0" in captured["user"]          # manifests injected
    assert "AWS SDK" in captured["user"]                # markers injected
    assert str(p.resolve()) in captured["user"]        # PROJECT_PATH (resolved) injected


def test_assess_run_empty_project(tmp_path, monkeypatch):
    p = tmp_path / "empty"
    p.mkdir()
    skill = {"id": "s", "fm": {"recipe": "s", "target": "T",
                               "languages": ["python"], "domain_guide": "domains/python.md"}}
    monkeypatch.setattr("tmb.assess.llm.ask",
                        lambda system, user, **kw: ("## Project snapshot\n(empty)\n", None))
    out_dir = tmp_path / "job"
    out_dir.mkdir()
    _, _, scan = assess.run(p, skill, out_dir, model="x", verbose=False)
    assert scan["inventory"]["total_files"] == 0
    assert scan["markers"] == "(none detected)"