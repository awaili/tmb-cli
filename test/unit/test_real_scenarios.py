"""Real-scenario tests: run the actual code paths against the bundled migration
fixtures (test/<demo>), not synthetic trees.

These exercise inventory.scan / file_list_for_plan / transform conventions /
risk marking / report scanning / mirror+apply+backup / and a full transform.run
against the *real* aws-sdk-to-tencent verify gate (residual-SDK scan), with a
mocked LLM producing realistic migrated output. No network, no real LLM.
"""
import json
import shutil
from pathlib import Path

import pytest

from tmb import inventory, skills, transform, fsutil, report

REPO = Path(__file__).resolve().parent.parent.parent
FIX = REPO / "test"

# Each bundled fixture -> (skill recipe, detected languages, marker labels,
# manifest basenames). Derived from running inventory.scan against the real
# trees, so the assertions track what the inventory actually produces for a
# genuine AWS/Alibaba/GCP/Azure/onprem/legacy/SQL project layout.
REAL_FIXTURES = [
    # --- source-cloud SDK demos (one per language/provider) ---
    ("py-boto3",          "aws-sdk-to-tencent",    ["python"],
     ["AWS SDK"],                                       ["requirements.txt"]),
    ("py-oss2",           "aliyun-sdk-to-tencent",  ["python"],
     ["Alibaba SDK"],                                   ["requirements.txt"]),
    ("gcp-py-storage",    "gcp-sdk-to-tencent",     ["python"],
     ["GCP SDK"],                                        ["requirements.txt"]),
    ("py-azure-blob",     "azure-sdk-to-tencent",   ["python"],
     ["Azure SDK"],                                     ["requirements.txt"]),
    ("java-aws-s3",       "aws-sdk-to-tencent",     ["java"],
     ["AWS SDK", "Oracle DB driver"],                   ["pom.xml"]),
    ("azure-java-blob",   "azure-sdk-to-tencent",    ["java"],
     ["Azure SDK"],                                     ["pom.xml"]),
    ("java-aliyun-oss",   "aliyun-sdk-to-tencent",   ["java"],
     ["Alibaba SDK"],                                   ["pom.xml"]),
    ("java-gcs",          "gcp-sdk-to-tencent",      ["java"],
     ["GCP SDK"],                                       ["pom.xml"]),
    ("cpp-aws-s3",        "aws-sdk-to-tencent",      ["cpp"],
     ["AWS SDK"],                                       ["CMakeLists.txt"]),
    # --- on-prem re-platforming: multi-middleware fingerprints ---
    ("onprem-java-app",   "onprem-to-tencent",       ["java"],
     ["Oracle DB driver", "Oracle PL/SQL"],
     ["pom.xml", "src/main/resources/application.yml"]),
    ("onprem-py-app",     "onprem-to-tencent",       ["python"],
     ["MySQL driver", "Kafka", "Redis", "MinIO / S3-compatible store",
      "Elasticsearch client", "Celery"],               ["requirements.txt"]),
    ("onprem-java-kafka", "onprem-to-tencent",        ["java"],
     ["Kafka"],                                         ["pom.xml"]),
    ("onprem-py-mq",      "onprem-to-tencent",        ["python"],
     ["RabbitMQ", "MongoDB"],                           ["requirements.txt"]),
    # --- language modernization ---
    ("java8-langmod",     "lang-modernize",           ["java"],
     ["Java legacy"],                                   ["pom.xml"]),
    ("py2-langmod",       "lang-modernize",           ["python"],
     ["Python 2"],                                       []),
    # --- SQL dialects ---
    ("oracle-pure-pkg",   "oracle-to-tdsql-pg-pure",  ["sql"],
     ["Oracle PL/SQL"],                                  []),
    ("mysql-proc",        "mysql-to-tdsql-pg",         ["sql"],
     ["MySQL dialect"],                                 []),
    ("sqlserver-tsproc",  "sqlserver-to-tdsql-pg",    ["sql"],
     ["SQL Server T-SQL"],                              []),
    ("sql-modernize",     "sql-modernize-tencent",    ["sql"],
     ["SQL cursor loop (modernization candidate)"],    []),
    # --- new-language AWS order services (longer business-logic files) ---
    ("go-aws-order",      "aws-sdk-to-tencent",       ["go"],
     ["Oracle PL/SQL", "AWS SDK for Go"],               ["go.mod"]),
    ("js-aws-order",      "aws-sdk-to-tencent",       ["javascript"],
     ["AWS SDK", "Oracle DB driver", "Oracle PL/SQL"], ["package.json"]),
    ("csharp-aws-order",  "aws-sdk-to-tencent",       ["csharp"],
     ["AWS SDK", "Oracle DB driver", "Oracle PL/SQL"], ["OrderService.csproj"]),
    ("php-aws-order",     "aws-sdk-to-tencent",        ["php"],
     ["AWS SDK", "Oracle DB driver", "Oracle PL/SQL"],  ["composer.json"]),
    ("ruby-aws-order",    "aws-sdk-to-tencent",        ["ruby"],
     ["AWS SDK", "Oracle DB driver", "Oracle PL/SQL"], ["Gemfile"]),
]


def _markers(res):
    # marker headers look like "### <label> (<count>+)" — strip only the
    # trailing count suffix (rsplit), so labels containing " ( ... )" survive.
    return [ln[4:].rsplit(" (", 1)[0] for ln in res["markers"].splitlines()
            if ln.startswith("### ")]


def _manifests(res):
    # manifest block lines look like "--- <relpath> ---"; strip both fences
    out = []
    for l in res["manifests"].splitlines():
        if l.startswith("--- "):
            out.append(l[4:].rsplit(" ---", 1)[0])
    return out


# ---------------------------------------------------------------------------
# 1. inventory.scan against the real bundled fixtures
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("demo,skill_id,langs,markers,manifests", REAL_FIXTURES)
def test_inventory_scan_real_fixture(demo, skill_id, langs, markers, manifests):
    """Each real migration fixture scans to the expected languages / SDK markers /
    manifests — the inventory's factual layer matches a genuine project layout."""
    res = inventory.scan(FIX / demo)
    inv = res["inventory"]

    assert sorted(inv["languages"]) == langs
    assert inv["total_files"] >= 1
    assert inv["total_loc"] > 0
    # every detected language reports a positive file count
    for l, stats in inv["languages"].items():
        assert stats["files"] >= 1 and stats["loc"] >= 0

    assert _markers(res) == markers, (
        f"{demo}: markers {_markers(res)} != {markers}")
    assert manifests == _manifests(res), (
        f"{demo}: manifests {_manifests(res)} != {manifests}")


def test_inventory_py2_langmod_has_no_manifest():
    """The Python 2 demo is a lone app.py with no build manifest — the inventory
    must report an empty manifest block, not a crash."""
    res = inventory.scan(FIX / "py2-langmod")
    assert _manifests(res) == []
    assert "Python 2" in _markers(res)
    assert res["inventory"]["total_files"] == 1


def test_inventory_onprem_py_app_skips_pycache():
    """onprem-py-app ships a __pycache__/app.cpython-39.pyc — the walk must skip
    both the cache dir and the .pyc binary, counting exactly one python file."""
    res = inventory.scan(FIX / "onprem-py-app")
    assert res["inventory"]["languages"]["python"]["files"] == 1
    file_list = {f["path"] for f in res["file_list"]}
    assert "app.py" in file_list
    assert not any("pyc" in p or "__pycache__" in p for p in file_list)


# ---------------------------------------------------------------------------
# 2. file_list_for_plan with the real skill — language filtering + config pickup
# ---------------------------------------------------------------------------

def test_file_list_for_plan_code_skill_includes_config_embedded():
    """A real code skill (onprem-to-tencent) over onprem-java-app must surface the
    Java source AND the embedded-SQL/config files (mapper XML, application.yml)
    so the plan can itemize Oracle SQL inside MyBatis mappers and connection
    config — the actual reason code skills pull in config files."""
    skill = skills.get_skill("onprem-to-tencent")
    lst = inventory.file_list_for_plan(FIX / "onprem-java-app", skill)
    by_path = {x["path"]: x for x in lst}

    assert "src/main/java/com/x/Repo.java" in by_path
    assert by_path["src/main/java/com/x/Repo.java"]["language"] == "java"
    # config/embedded files pulled in for a code skill
    assert by_path["src/main/resources/application.yml"]["language"] == "config"
    assert by_path["src/main/resources/mapper/OrderMapper.xml"]["obj_type"] == "embedded"
    # nothing leaks through with an empty path
    assert all(x["path"] for x in lst)


def test_file_list_for_plan_sql_skill_excludes_config_and_marks_dialect():
    """A real SQL skill over an Oracle package must list ONLY the .sql file (no
    config), tagged dialect=sql. SQL skills never pull in config/embedded files."""
    skill = skills.get_skill("oracle-to-tdsql-pg-pure")
    lst = inventory.file_list_for_plan(FIX / "oracle-pure-pkg", skill)
    assert [x["path"] for x in lst] == ["pkg_billing.pkb"]
    assert lst[0]["language"] == "sql" and lst[0]["dialect"] == "sql"
    assert all(x["obj_type"] == "file" for x in lst)


def test_file_list_for_plan_filters_to_skills_languages_across_langs():
    """The aws-sdk-to-tencent skill lists 8 languages; over each new-language order
    fixture it must surface exactly that fixture's code file in its own language
    and nothing from another language family."""
    skill = skills.get_skill("aws-sdk-to-tencent")
    cases = [("go-aws-order", "main.go", "go"),
             ("js-aws-order", "order-service.js", "javascript"),
             ("csharp-aws-order", "Program.cs", "csharp"),
             ("php-aws-order", "order_service.php", "php"),
             ("ruby-aws-order", "order_service.rb", "ruby")]
    for demo, fname, lang in cases:
        lst = inventory.file_list_for_plan(FIX / demo, skill)
        langs = {x["language"] for x in lst}
        # exactly this fixture's language and nothing from another family — a
        # membership check (`lang in langs`) would still pass if a stray file
        # from a different code language leaked through.
        assert langs == {lang}, f"{demo}: expected only {{{lang}}}, got {langs}"
        assert any(x["path"] == fname and x["language"] == lang for x in lst), demo
        # no stray config files in these single-source-file demos
        assert "config" not in langs, f"{demo}: unexpected config files"


# ---------------------------------------------------------------------------
# 3. transform._global_conventions for the real skills (region / creds / onprem)
# ---------------------------------------------------------------------------

def test_global_conventions_aws_skill_region_and_creds():
    """The AWS migration convention block must name the Tencent region (ap-*),
    the SecretId/SecretKey credential env vars, and echo build_changes — and must
    NOT emit the onprem self-hosted-endpoint warning."""
    skill = skills.get_skill("aws-sdk-to-tencent")
    plan = {"build_changes": [
        {"file": "requirements.txt", "change": "boto3 -> cos-python-sdk-v5"},
        {"file": "pom.xml", "change": "add cos sdk dependency"},
    ]}
    txt = transform._global_conventions(plan, skill)
    assert "Tencent Cloud SDK + TencentDB" in txt
    assert "ap-guangzhou" in txt
    assert "TENCENTCLOUD_SECRET_ID" in txt and "TENCENTCLOUD_SECRET_KEY" in txt
    assert "requirements.txt: boto3 -> cos-python-sdk-v5" in txt
    assert "pom.xml: add cos sdk dependency" in txt
    # the onprem self-hosted warning is onprem-only
    assert "self-hosted endpoints" not in txt


def test_global_conventions_onprem_skill_self_hosted_warning():
    """The onprem-to-tencent convention block must warn against keeping
    localhost / 127.0.0.1 / 10.* / 192.168.* / 172.16-31.* endpoints, because the
    verify gate fails on any literal self-hosted endpoint in onprem migrations."""
    skill = skills.get_skill("onprem-to-tencent")
    plan = {"build_changes": [{"file": "requirements.txt",
                                "change": "pymysql -> stay (retarget host)"}]}
    txt = transform._global_conventions(plan, skill)
    assert "self-hosted endpoints" in txt
    for lit in ("localhost", "127.0.0.1", "10.*", "192.168.*", "172.16-31.*"):
        assert lit in txt
    assert "Tencent Cloud managed services" in txt


# ---------------------------------------------------------------------------
# 4. transform._mark_risks_in_out — real risk-point strings, real file types
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("demo,rel,prefix,point", [
    ("py-boto3", "uploader.py", "# ",
     "uploader.py IAM policy parity needs manual review (compare policies)"),
    ("java-aws-s3", "src/main/java/com/x/S3Uploader.java", "// ",
     "src/main/java/com/x/S3Uploader.java Oracle JDBC driver -> TencentDB manual cutover"),
    ("onprem-java-app", "src/main/resources/mapper/OrderMapper.xml", "<!-- ",
     "src/main/resources/mapper/OrderMapper.xml embedded Oracle NVL/SYSDATE needs manual SQL rewrite"),
    ("sql-oracle-red", "export_log.sql", "-- ",
     "export_log.sql UTL_FILE file I/O has no Tencent equivalent (manual)"),
    ("mysql-proc", "proc.sql", "-- ",
     "proc.sql IFNULL -> COALESCE behavior diff for NULL aggregates"),
])
def test_mark_risks_real_scenarios(tmp_path, demo, rel, prefix, point):
    """A real-shaped migration risk point naming a real fixture file must inject
    the correct comment style for that file type, preserve the body verbatim, and
    report the file as marked. Mirrors how risks[] from a real plan flow into out/.
    The risk point uses the file's full out-tree relpath so the extractor regex
    (which matches paths containing '/') resolves it correctly."""
    out = tmp_path / "out"
    src = FIX / demo
    # copy the single target file into the synthetic out tree at its rel path
    dst = out / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / rel, dst)
    original = dst.read_text()

    plan = {"risks": [{"point": point, "min_human_step": "manual review"}]}
    marked = transform._mark_risks_in_out(plan, out)

    assert len(marked) == 1
    assert marked[0]["path"] == rel
    txt = dst.read_text()
    # the marker uses the right comment syntax for the extension
    assert txt.startswith(prefix + "tmb-uncertain"), f"{rel}: prefix {prefix!r}"
    assert "preserve verbatim" in txt
    # the original body is preserved unchanged after the marker block
    assert original in txt
    # the risk point text (truncated to 160 chars in the marker) is reflected
    assert point[:40] in txt


def test_mark_risks_real_onprem_app_multiple_risks_aggregate(tmp_path):
    """onprem-py-app touches MySQL + Redis + Kafka + ES + Celery + MinIO; a real
    plan may file several risks against the same app.py. They must aggregate into
    one tmb-uncertain block (capped at 4 points), not overwrite the file N times."""
    out = tmp_path / "out"
    out.mkdir()
    shutil.copy2(FIX / "onprem-py-app" / "app.py", out / "app.py")
    original = (out / "app.py").read_text()
    plan = {"risks": [
        {"point": "app.py MySQL -> TencentDB connection retarget", "min_human_step": "x"},
        {"point": "app.py Redis -> Tencent Redis (proxy mode)", "min_human_step": "x"},
        {"point": "app.py Kafka -> CKafka SASL endpoint", "min_human_step": "x"},
        {"point": "app.py MinIO -> COS credential model diff", "min_human_step": "x"},
        {"point": "app.py ES -> Tencent ES index mapping review", "min_human_step": "x"},
    ]}
    marked = transform._mark_risks_in_out(plan, out)
    assert len(marked) == 1 and marked[0]["path"] == "app.py"
    txt = (out / "app.py").read_text()
    assert txt.startswith("# tmb-uncertain")
    # only the first 4 risk points are listed (5th is dropped by the cap)
    assert "MySQL" in txt and "Redis" in txt and "Kafka" in txt and "MinIO" in txt
    assert "index mapping review" not in txt  # 5th point capped out
    assert original in txt  # body preserved verbatim


# ---------------------------------------------------------------------------
# 5. report._scan_uncertain over a real-shaped migrated out tree
# ---------------------------------------------------------------------------

def test_scan_uncertain_finds_markers_across_file_types(tmp_path):
    """After a real migration, tmb-uncertain markers land in .py / .java / .sql /
    .xml files. report._scan_uncertain must locate each with a file:line prefix so
    the execution report can list what still needs human review."""
    out = tmp_path / "out"
    (out / "src").mkdir(parents=True)
    (out / "src" / "uploader.py").write_text(
        "# tmb-uncertain: IAM policy parity needs manual review\n"
        "from qcloud_cos import CosS3Client\n")
    (out / "src" / "S3Uploader.java").write_text(
        "// tmb-uncertain: Oracle JDBC cutover manual\n"
        "package com.x;\n")
    (out / "mapper.xml").write_text(
        "<!-- tmb-uncertain: embedded NVL/SYSDATE manual -->\n<mapper/>\n")
    (out / "export_log.sql").write_text(
        "-- tmb-uncertain: UTL_FILE no Tencent equivalent\n"
        "SELECT 1;\n")
    # a clean file with no marker is ignored
    (out / "clean.py").write_text("x = 1\n")

    hits = report._scan_uncertain(out, tmp_path)
    paths = {h.split(":")[0] for h in hits}
    assert {"src/uploader.py", "src/S3Uploader.java", "mapper.xml",
            "export_log.sql"} <= paths
    assert "clean.py" not in paths
    # each hit carries a line number and the trailing text
    py_hit = next(h for h in hits if h.startswith("src/uploader.py"))
    assert ":1: " in py_hit and "IAM policy parity" in py_hit


def test_scan_uncertain_missing_out_root_is_empty(tmp_path):
    assert report._scan_uncertain(None, tmp_path) == []
    assert report._scan_uncertain(tmp_path / "nope", tmp_path) == []


# ---------------------------------------------------------------------------
# 6. fsutil.mirror_tree / apply_to_source / backup round-trip on real fixtures
# ---------------------------------------------------------------------------

def test_mirror_tree_real_onprem_java_app_completes(tmp_path):
    """Mirror the real onprem-java-app tree (nested src/main/{java,resources},
    pom.xml) and assert the full tree is reproduced verbatim under out/."""
    src = FIX / "onprem-java-app"
    out = tmp_path / "out"
    fsutil.mirror_tree(src, out)

    for rel in ("pom.xml", "src/main/java/com/x/Repo.java",
                "src/main/resources/application.yml",
                "src/main/resources/mapper/OrderMapper.xml"):
        assert (out / rel).exists(), rel
        assert (out / rel).read_text() == (src / rel).read_text(), rel


def test_mirror_tree_real_onprem_py_app_skips_pycache(tmp_path):
    """onprem-py-app carries __pycache__/app.cpython-39.pyc; the mirror must drop
    the cache dir and the .pyc but keep app.py and requirements.txt."""
    src = FIX / "onprem-py-app"
    out = tmp_path / "out"
    fsutil.mirror_tree(src, out)
    assert (out / "app.py").exists()
    assert (out / "requirements.txt").exists()
    assert not (out / "__pycache__").exists()
    assert not any(p.suffix == ".pyc" for p in out.rglob("*"))


def test_apply_and_backup_roundtrip_real_java_fixture(tmp_path, monkeypatch):
    """Simulate a real migration of onprem-java-app: backup the source, mirror to
    out, rewrite Repo.java + application.yml in out/, apply back to source. The
    source must hold the migrated content and the backup the originals."""
    src = FIX / "onprem-java-app"
    work = tmp_path / "work"
    shutil.copytree(src, work / "src")
    src_root = work / "src"
    out_root = work / "out"
    fsutil.mirror_tree(src_root, out_root)
    monkeypatch.setattr("tmb.fsutil.BACKUP_DIR", str(tmp_path / "backups"))

    repo_rel = "src/main/java/com/x/Repo.java"
    yml_rel = "src/main/resources/application.yml"
    new_repo = (out_root / repo_rel).read_text() + "\n// migrated to TencentDB\n"
    new_yml = "spring:\n  datasource:\n    url: jdbc:postgresql://<tencentdb-host>:5432/orders\n"
    (out_root / repo_rel).write_text(new_repo)
    (out_root / yml_rel).write_text(new_yml)

    bdir = fsutil.backup_source(src_root)
    fsutil.apply_to_source(out_root, src_root, [repo_rel, yml_rel])

    assert "migrated to TencentDB" in (src_root / repo_rel).read_text()
    assert "jdbc:postgresql" in (src_root / yml_rel).read_text()
    # backup holds the pre-apply originals
    assert "migrated to TencentDB" not in (bdir / repo_rel).read_text()
    assert "jdbc:oracle:" in (bdir / yml_rel).read_text()


# ---------------------------------------------------------------------------
# 7. transform.run end-to-end on the real py-boto3 fixture + real verify gate
#    (mocked LLM produces a realistic qcloud_cos migration -> 0 residual -> PASS)
# ---------------------------------------------------------------------------

MIGRATED_UPLOADER = (
    "from qcloud_cos import CosS3Client\n"
    "import os\n"
    "\n"
    "REGION = os.environ.get(\"COS_REGION\", \"ap-guangzhou\")\n"
    "s3 = CosS3Client(SecretId=os.environ[\"TENCENTCLOUD_SECRET_ID\"],\n"
    "                SecretKey=os.environ[\"TENCENTCLOUD_SECRET_KEY\"], Region=REGION)\n"
    "\n"
    "def upload(bucket, key, body):\n"
    "    s3.put_object(Bucket=bucket, Key=key, Body=body)\n"
    "def download(bucket, key):\n"
    "    return s3.get_object(Bucket=bucket, Key=key)[\"Body\"].read()\n"
)
MIGRATED_REQS = "cos-python-sdk-v5>=1.9\n"


def _real_llm(system, user, **kw):
    """Return a realistic qcloud_cos migration keyed off the File: line in the
    transform prompt — no boto3 anywhere, so the real verify gate passes."""
    import re
    m = re.search(r"File: ([\w./-]+)", user)
    rel = m.group(1) if m else ""
    if rel == "requirements.txt":
        return MIGRATED_REQS, {"prompt_tokens": 1, "completion_tokens": 1}
    return MIGRATED_UPLOADER, {"prompt_tokens": 2, "completion_tokens": 3}


def test_transform_run_real_py_boto3_with_real_verify_gate(tmp_path, monkeypatch):
    """The headline real scenario: run the full transform pipeline against the
    actual py-boto3 fixture, the actual aws-sdk-to-tencent skill (with its real
    residual-SDK verify.py gate), and a mocked LLM that emits a clean qcloud_cos
    migration. The real verify.py must report 0 residual AWS references -> ok=True."""
    src = FIX / "py-boto3"
    skill = skills.get_skill("aws-sdk-to-tencent")  # real skill, real verify.py
    out_dir = tmp_path / "job"
    plan = {
        "recipe": "aws-sdk-to-tencent",
        "target": "Tencent Cloud SDK + TencentDB",
        "scope": ["application"],
        "strategy": "switch deps, rewrite SDK calls",
        "build_changes": [
            {"file": "requirements.txt", "change": "replace boto3 with cos-python-sdk-v5",
             "risk": "low"},
        ],
        "items": [
            {"path": "uploader.py", "language": "python", "obj_type": "file",
             "scope": "application", "level": "green",
             "change": "replace boto3 S3 with qcloud_cos CosS3Client"},
        ],
        "risks": [
            {"severity": "high",
             "point": "uploader.py IAM policy parity needs manual review",
             "min_human_step": "compare policies"},
        ],
        "heal": {},
    }
    monkeypatch.setattr("tmb.transform.llm.ask", _real_llm)

    state = transform.run(src, skill, out_dir, plan, model="x", verbose=False)

    # the migrated uploader uses qcloud_cos and the Tencent region; no boto3
    out_up = (out_dir / "out" / "uploader.py").read_text()
    assert "qcloud_cos" in out_up and "ap-guangzhou" in out_up
    assert "boto3" not in out_up
    # the tmb-uncertain red-risk marker is prepended (IAM parity risk)
    assert out_up.startswith("# tmb-uncertain") or "tmb-uncertain" in out_up
    # requirements.txt switched to the Tencent COS SDK
    assert "cos-python-sdk-v5" in (out_dir / "out" / "requirements.txt").read_text()
    assert "boto3" not in (out_dir / "out" / "requirements.txt").read_text()

    # the REAL aws-sdk-to-tencent verify gate ran and found 0 residual AWS refs
    assert state["verify"]["skipped"] is False
    assert state["verify"]["ok"] is True, state["verify"]["output"]
    assert "OK (0 hits)" in state["verify"]["output"]

    # changes recorded with levels; usage accumulated from the 2 LLM calls
    paths = {c["path"]: c for c in state["changes"]}
    assert "uploader.py" in paths and "requirements.txt" in paths
    assert "green" in {c["level"] for c in state["changes"]}
    assert "red" in {c["level"] for c in state["changes"]}  # IAM risk marker
    assert state["usage"]["in"] > 0 and state["applied"] is False

    # transform.json persisted and parseable
    tj = json.loads((out_dir / "transform.json").read_text())
    assert tj["verify"]["ok"] is True


def test_transform_run_real_py_boto3_apply_writes_back(tmp_path, monkeypatch):
    """--apply on the real py-boto3 fixture must copy the migrated files back into
    the source tree (after a backup), leaving the source boto3-free."""
    # work on a copy so we don't mutate the bundled fixture
    src = tmp_path / "py-boto3"
    shutil.copytree(FIX / "py-boto3", src)
    skill = skills.get_skill("aws-sdk-to-tencent")
    out_dir = tmp_path / "job"
    plan = {
        "recipe": "aws-sdk-to-tencent", "target": "Tencent Cloud SDK + TencentDB",
        "scope": ["application"], "strategy": "x",
        "build_changes": [{"file": "requirements.txt", "change": "boto3 -> cos-python-sdk-v5",
                            "risk": "low"}],
        "items": [{"path": "uploader.py", "language": "python", "obj_type": "file",
                   "scope": "application", "level": "green",
                   "change": "boto3 S3 -> qcloud_cos"}],
        "risks": [], "heal": {},
    }
    monkeypatch.setattr("tmb.fsutil.BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setattr("tmb.transform.llm.ask", _real_llm)

    state = transform.run(src, skill, out_dir, plan, apply=True,
                          model="x", verbose=False)
    assert state["applied"] is True
    assert Path(state["backup"]).exists()

    # source now holds the migrated code; the backup holds the boto3 originals
    assert "qcloud_cos" in (src / "uploader.py").read_text()
    assert "boto3" not in (src / "uploader.py").read_text()
    assert "boto3" in Path(state["backup"], "uploader.py").read_text()