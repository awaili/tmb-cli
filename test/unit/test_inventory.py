"""tmb.inventory: file walking, language detection, scan stats, markers, manifests."""
import re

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


def test_go_detection_and_markers(tmp_path):
    p = tmp_path / "goproj"
    (p / "cmd").mkdir(parents=True)
    (p / "cmd" / "main.go").write_text(
        "package main\n"
        'import "github.com/aws/aws-sdk-go/service/s3"\n'
        "func main() { _ = s3.New(nil) }\n")
    (p / "go.mod").write_text("module x\ngo 1.16\n")
    files = list(inventory.walk(p))
    langs = {l for _, _, l in files}
    assert langs == {"go"}
    assert any(rp == "cmd/main.go" for _, rp, _ in files)
    res = inventory.scan(p)
    assert res["inventory"]["languages"]["go"]["files"] == 1
    assert "AWS SDK for Go" in res["markers"]
    assert "go.mod" in res["manifests"]
    # a Go code skill picks up the .go file and the config/manifest embedded files
    skill = {"fm": {"languages": ["java", "python", "cpp", "go"]}}
    lst = inventory.file_list_for_plan(p, skill)
    paths = [x["path"] for x in lst]
    assert "cmd/main.go" in paths
    assert any(x["language"] == "go" for x in lst)


def test_multi_language_detection_and_markers(tmp_path):
    """JS/C#/PHP/Ruby detection + source-SDK markers; Kotlin/Scala route to java."""
    from tmb import skills
    p = tmp_path / "poly"
    (p / "cmd").mkdir(parents=True)
    (p / "cmd" / "up.js").write_text("const {S3Client}=require('@aws-sdk/client-s3');\n")
    (p / "cmd" / "Blob.cs").write_text("using Azure.Storage.Blobs;\n")
    (p / "cmd" / "oss.php").write_text("<?php use OSS\\OssClient;\n")
    (p / "cmd" / "s3.rb").write_text("require 'aws-sdk-s3'; Aws::S3::Client.new\n")
    (p / "cmd" / "K.kt").write_text("import com.amazonaws.services.s3.AmazonS3\n")
    (p / "cmd" / "S.scala").write_text("import scala.collection.JavaConverters._\n")
    (p / "package.json").write_text('{"name":"x","dependencies":{"@aws-sdk/client-s3":"^3"}}\n')
    files = list(inventory.walk(p))
    langs = {l for _, _, l in files}
    assert langs == {"javascript", "csharp", "php", "ruby", "java"}  # kt+scala -> java
    res = inventory.scan(p)
    inv = res["inventory"]["languages"]
    assert inv["javascript"]["files"] == 1 and inv["csharp"]["files"] == 1
    assert inv["php"]["files"] == 1 and inv["ruby"]["files"] == 1
    assert inv["java"]["files"] == 2  # kt + scala
    # source-SDK markers fire across the new languages
    markers = res["markers"]
    assert "AWS SDK" in markers and "Azure SDK" in markers and "Alibaba SDK" in markers
    assert "Scala 2.12 legacy" in markers
    assert "package.json" in res["manifests"]
    # a code skill picks up all these files + the package.json manifest-embedded is via config? package.json is a manifest, not config-ext;
    # file_list_for_plan includes code files of listed languages:
    skill = {"fm": {"languages": ["java", "python", "cpp", "go", "javascript", "csharp", "php", "ruby"]}}
    lst = inventory.file_list_for_plan(p, skill)
    paths = {x["path"] for x in lst}
    assert {"cmd/up.js", "cmd/Blob.cs", "cmd/oss.php", "cmd/s3.rb", "cmd/K.kt", "cmd/S.scala"} <= paths
    # each new language resolves to its own domain guide (no cross-language noise)
    s = skills.get_skill("aws-sdk-to-tencent")
    assert "cos-nodejs-sdk-v5" in skills.domain_guide_text(s, language="javascript")
    assert "Tencent.QCloud.Cos.Sdk" in skills.domain_guide_text(s, language="csharp")
    assert "qcloud/cos-sdk-v5" in skills.domain_guide_text(s, language="php")
    assert "no official COS Ruby SDK" in skills.domain_guide_text(s, language="ruby")
    # Kotlin/Scala route to the Java guide
    assert "AmazonS3" in skills.domain_guide_text(s, language="java")


def test_file_list_for_plan_filters_by_language(tmp_path):
    p = make_tree(tmp_path)
    skill = {"fm": {"languages": ["sql"]}}
    lst = inventory.file_list_for_plan(p, skill)
    paths = [x["path"] for x in lst]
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


# --- skip rules: dirs, files, suffixes ---

def test_walk_skips_all_skip_dirs(tmp_path):
    p = tmp_path / "proj"
    for d in ("dist", "build", "target", "vendor", "__pycache__", ".venv",
              "venv", ".idea", ".vscode", ".next", "coverage", "out", ".gradle",
              "cmake-build-debug"):
        (p / d).mkdir(parents=True)
        (p / d / "x.py").write_text("import boto3\n")
    # .git and node_modules are also skipped (and any hidden dir starting with .)
    (p / ".hidden").mkdir(parents=True)
    (p / ".hidden" / "y.py").write_text("import boto3\n")
    (p / "keep.py").write_text("import boto3\n")
    rels = [r for _, r, _ in inventory.walk(p)]
    assert rels == ["keep.py"]


def test_walk_skips_lock_and_dsstore_files(tmp_path):
    p = tmp_path / "proj"
    p.mkdir()
    for f in ("package-lock.json", "go.sum", "yarn.lock", "pnpm-lock.yaml",
              ".DS_Store"):
        (p / f).write_text("x\n")
    (p / "keep.py").write_text("import boto3\n")
    rels = [r for _, r, _ in inventory.walk(p)]
    assert rels == ["keep.py"]


def test_walk_skips_binary_and_min_suffixes(tmp_path):
    p = tmp_path / "proj"
    p.mkdir()
    for f, data in [("a.min.js", "x"), ("b.min.css", "x"), ("c.pyc", b"\x00"),
                    ("d.class", b"\x00"), ("e.o", b"\x00"), ("f.so", b"\x00"),
                    ("g.a", b"\x00"), ("h.exe", b"MZ"), ("keep.js", "x")]:
        if isinstance(data, bytes):
            (p / f).write_bytes(data)
        else:
            (p / f).write_text(data)
    rels = [r for _, r, _ in inventory.walk(p)]
    assert rels == ["keep.js"]


# --- language detection edge cases ---

def test_sql_dialect_extensions_detected(tmp_path):
    p = tmp_path / "db"
    p.mkdir()
    for ext in (".pks", ".pkb", ".trg", ".vw", ".func"):
        (p / ("spec" + ext)).write_text("BEGIN NULL; END;\n")
    langs = {l for _, _, l in inventory.walk(p)}
    assert langs == {"sql"}


def test_csharp_and_modern_js_extensions(tmp_path):
    p = tmp_path / "proj"
    p.mkdir()
    for f in ("A.cs", "B.csx", "c.mjs", "d.cjs", "e.jsx", "f.tsx", "g.ts"):
        (p / f).write_text("x\n")
    langs = {l for _, _, l in inventory.walk(p)}
    assert langs == {"csharp", "javascript"}


def test_c_cpp_extensions_route_to_cpp(tmp_path):
    p = tmp_path / "proj"
    p.mkdir()
    for f in ("a.c", "b.cc", "c.cxx", "d.h", "e.hpp", "f.hh"):
        (p / f).write_text("x\n")
    assert {l for _, _, l in inventory.walk(p)} == {"cpp"}


# --- manifests ---

def test_manifests_capture_named_manifests(tmp_path):
    p = tmp_path / "proj"
    p.mkdir()
    (p / "pom.xml").write_text("<project><x/></project>\n")
    (p / "build.gradle").write_text("plugins { }\n")
    (p / "package.json").write_text('{"name":"x"}\n')
    (p / "go.mod").write_text("module x\n")
    (p / "cmakelists.txt").write_text("cmake_minimum_required(VERSION 3.10)\n")
    (p / "composer.json").write_text('{"name":"x"}\n')
    (p / "Gemfile").write_text("source 'https://rubygems.org'\n")
    (p / "packages.config").write_text("<packages/>\n")
    res = inventory.scan(p)
    m = res["manifests"]
    for name in ("pom.xml", "build.gradle", "package.json", "go.mod",
                 "cmakelists.txt", "composer.json", "Gemfile", "packages.config"):
        assert name in m


def test_manifest_truncated_to_max_bytes(tmp_path):
    p = tmp_path / "proj"
    p.mkdir()
    big = "x" * (inventory.MAX_MANIFEST_BYTES + 500)
    (p / "requirements.txt").write_text(big)
    res = inventory.scan(p)
    # the captured manifest is capped
    assert "x" * 100 in res["manifests"]
    assert ("x" * (inventory.MAX_MANIFEST_BYTES + 100)) not in res["manifests"]


# --- markers ---

def test_marker_hits_capped_per_category(tmp_path):
    p = tmp_path / "proj"
    p.mkdir()
    # many boto3 hits across files, but only MAX_MARKER_HITS_PER_CAT are recorded
    for i in range(inventory.MAX_MARKER_HITS_PER_CAT + 10):
        (p / ("f%d.py" % i)).write_text("import boto3\n")
    res = inventory.scan(p)
    # the AWS SDK category header reports (MAX_MARKER_HITS_PER_CAT)+ hits
    assert "AWS SDK" in res["markers"]
    # the header's (N+) count is the real signal: collection is capped at
    # MAX_MARKER_HITS_PER_CAT, so N must equal the cap (not the 16 hits that
    # would be collected if the cap guard were removed).
    m = re.search(r"### AWS SDK \((\d+)\+\)", res["markers"])
    assert m, f"no AWS SDK header with count: {res['markers']!r}"
    assert int(m.group(1)) == inventory.MAX_MARKER_HITS_PER_CAT
    # and the displayed bullets never exceed the cap
    lines = res["markers"].splitlines()
    in_aws = False
    bullets = 0
    for ln in lines:
        if ln.startswith("### AWS SDK"):
            in_aws = True
            continue
        if ln.startswith("### "):
            in_aws = False
        elif in_aws and ln.startswith("  - "):
            bullets += 1
    assert bullets <= inventory.MAX_MARKER_HITS_PER_CAT


def test_scan_all_marker_categories_fire(tmp_path):
    """Spot-check that the major source-SDK / DB / middleware markers all fire."""
    p = tmp_path / "poly"
    p.mkdir()
    (p / "a.py").write_text(
        "import boto3\n"
        "import oss2\n"
        "import redis\n"
        "import pymongo\n"
        "import celery\n"
        "from elasticsearch import Elasticsearch\n")
    (p / "b.py").write_text(
        "import mysql.connector\nimport cx_Oracle\n")
    (p / "c.py").write_text("from minio import Minio\nimport pymemcache\n")
    (p / "d.sql").write_text("SELECT NVL(x, 0), GETDATE(), @@IDENTITY FROM t;\n")
    res = inventory.scan(p)
    m = res["markers"]
    for label in ("AWS SDK", "Alibaba SDK", "Redis", "MongoDB", "Celery",
                  "Elasticsearch client", "MySQL driver", "Oracle DB driver",
                  "Oracle PL/SQL", "SQL Server T-SQL",
                  "MinIO / S3-compatible store", "Memcached"):
        assert label in m, label


def test_container_and_k8s_markers_detected(tmp_path):
    """containerize/microservice-relevant markers fire: a Dockerfile and a k8s
    manifest are surfaced in the inventory."""
    p = tmp_path / "proj"
    p.mkdir()
    (p / "k8s").mkdir()
    (p / "Dockerfile").write_text("FROM eclipse-temurin:21-jre\nCOPY app.jar /app.jar\n")
    (p / "k8s" / "deployment.yaml").write_text(
        "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: x\n")
    (p / "k8s" / "service.yaml").write_text("kind: Service\n")
    res = inventory.scan(p)
    m = res["markers"]
    assert "Containerfile / Dockerfile" in m
    assert "Kubernetes manifest" in m
    # Dockerfile is captured as a manifest
    assert "Dockerfile" in res["manifests"]


# --- file_list_for_plan edge cases ---

def test_file_list_for_plan_empty_languages_includes_everything(tmp_path):
    """No languages listed -> no language filter: all code files included, but
    config/embedded files are still excluded (empty languages is not a code skill)."""
    p = tmp_path / "proj"
    p.mkdir()
    (p / "a.py").write_text("x\n")
    (p / "b.java").write_text("x\n")
    (p / "app.yml").write_text("x: 1\n")
    skill = {"fm": {"languages": []}}
    lst = inventory.file_list_for_plan(p, skill)
    langs = {x["language"] for x in lst}
    paths = {x["path"] for x in lst}
    assert {"python", "java"} <= langs
    # empty-languages is NOT a code skill -> config files excluded
    assert "config" not in langs
    assert "app.yml" not in paths


def test_file_list_for_plan_sql_skill_excludes_config(tmp_path):
    """A pure-SQL skill (no code language) must NOT pull in config/embedded files."""
    p = tmp_path / "proj"
    p.mkdir()
    (p / "s.sql").write_text("SELECT 1;\n")
    (p / "app.yml").write_text("x: 1\n")
    skill = {"fm": {"languages": ["sql"]}}
    lst = inventory.file_list_for_plan(p, skill)
    paths = [x["path"] for x in lst]
    assert "s.sql" in paths
    assert "app.yml" not in paths
    assert all(x["obj_type"] == "file" for x in lst)


def test_file_list_for_plan_marks_sql_dialect(tmp_path):
    p = tmp_path / "proj"
    p.mkdir()
    (p / "a.sql").write_text("SELECT 1;\n")
    (p / "b.pks").write_text("x\n")
    skill = {"fm": {"languages": ["sql"]}}
    lst = inventory.file_list_for_plan(p, skill)
    by_path = {x["path"]: x for x in lst}
    assert by_path["a.sql"]["dialect"] == "sql"
    assert by_path["b.pks"]["dialect"] == "sql"
    # non-sql files have empty dialect
    (p / "c.py").write_text("x\n")
    skill2 = {"fm": {"languages": ["python"]}}
    lst2 = inventory.file_list_for_plan(p, skill2)
    assert next(x for x in lst2 if x["path"] == "c.py")["dialect"] == ""


def test_scan_empty_dir(tmp_path):
    p = tmp_path / "empty"
    p.mkdir()
    res = inventory.scan(p)
    assert res["inventory"]["total_files"] == 0
    assert res["inventory"]["languages"] == {}
    assert res["markers"] == "(none detected)"
    assert res["manifests"] == "(no manifests)"
    assert res["file_list"] == []
