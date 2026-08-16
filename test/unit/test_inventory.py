"""tmb.inventory: file walking, language detection, scan stats, markers, manifests."""
from tmb import inventory


def make_tree(tmp_path):
    p = tmp_path / "proj"
    (p / "src" / "main" / "java" / "com" / "x").mkdir(parents=True)
    (p / "src" / "main" / "python").mkdir(parents=True)
    (p / "sql").mkdir(parents=True)
    (p / "node_modules" / "pkg").mkdir(parents=True)
    (p / ".git" / "refs").mkdir(parents=True)

    (p / "src/main/java/com/x/App.java").write_text(
        "package com.x;\n"
        "import com.amazonaws.services.s3.AmazonS3;\n"
        "class App { void go() { } }\n")
    (p / "src/main/python/upload.py").write_text(
        "import boto3\n"
        "def up(): return boto3.client('s3')\n")
    (p / "sql/settle.sql").write_text(
        "CREATE OR REPLACE PROCEDURE settle AS\n"
        "BEGIN\n"
        "  NULL;\n"
        "END;\n")
    (p / "src/main/java/com/x/Tiny.java").write_text("class Tiny { }\n")
    (p / "node_modules/pkg/ignored.py").write_text("import boto3\n")
    (p / ".git/config").write_text("[core]\n")
    (p / "src/main/python/up.pyc").write_bytes(b"\x00\x01")  # binary, skipped
    (p / "pom.xml").write_text("<project/>\n")
    (p / "src/main/resources").mkdir(parents=True)
    (p / "src/main/resources/application.yml").write_text(
        "datasource:\n  url: jdbc:oracle:thin:@localhost:1521:orcl\n")
    return p


def test_walk_languages_and_skips(tmp_path):
    p = make_tree(tmp_path)
    files = sorted(inventory.walk(p))
    rels = [r for _, r, _ in files]
    # node_modules and .git are skipped
    assert not any("node_modules" in r or ".git" in r for r in rels)
    # binary .pyc skipped
    assert not any(r.endswith(".pyc") for r in rels)
    # languages detected
    langs = {l for _, _, l in files}
    assert langs == {"java", "python", "sql"}
    assert "src/main/java/com/x/App.java" in rels


def test_scan_stats_and_manifests(tmp_path):
    p = make_tree(tmp_path)
    res = inventory.scan(p)
    inv = res["inventory"]
    assert inv["total_files"] == 4          # 2 java + 1 python + 1 sql
    assert inv["languages"]["java"]["files"] == 2
    assert inv["languages"]["python"]["files"] == 1
    assert inv["languages"]["sql"]["files"] == 1
    assert inv["total_loc"] > 0
    # manifest captured
    assert "pom.xml" in res["manifests"]
    assert "<project/>" in res["manifests"]


def test_scan_markers_detected(tmp_path):
    p = make_tree(tmp_path)
    res = inventory.scan(p)
    assert "AWS SDK" in res["markers"]
    assert "Oracle DB driver" in res["markers"]
    # marker hits include a file:line prefix
    assert "App.java:2" in res["markers"]
    # config file (application.yml) is picked up as embedded + markers scanned
    assert "application.yml" in res["markers"]


def test_scan_no_markers(tmp_path):
    p = tmp_path / "clean"
    p.mkdir()
    (p / "a.py").write_text("def f(): pass\n")
    res = inventory.scan(p)
    assert res["markers"] == "(none detected)"


def test_file_list_for_plan_filters_by_language(tmp_path):
    p = make_tree(tmp_path)
    skill = {"fm": {"languages": ["sql"]}}
    lst = inventory.file_list_for_plan(p, skill)
    paths = [x["path"] for x in lst]
    assert all(paths), "no empty paths"
    assert all(x["language"] == "sql" for x in lst)
    assert "sql/settle.sql" in paths
    assert not any("java" in x["language"] for x in lst)


def test_file_list_for_plan_code_skill_includes_config(tmp_path):
    p = make_tree(tmp_path)
    skill = {"fm": {"languages": ["java"]}}
    lst = inventory.file_list_for_plan(p, skill)
    langs = {x["language"] for x in lst}
    assert "java" in langs
    assert "config" in langs          # application.yml embedded file
    assert any(x["obj_type"] == "embedded" for x in lst)


def test_walk_missing_dir_yields_nothing(tmp_path):
    assert list(inventory.walk(tmp_path / "nope")) == []
