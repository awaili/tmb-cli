#!/usr/bin/env python3
"""Thorough end-to-end test harness for tmb.

Per demo, runs `tmb run` and asserts:
  A. deliverables: overview/plan/plan.md/test-plan/report/transform.json + out/
  B. plan.json: recipe matches; structural validity (item fields, risk==red, scope);
     code skills have >=1 build_changes (dep switch) -- except onprem-to-tencent
     (data-plane retarget may have no dep swap; retarget correctness is gated by D/E/F); >=1 item
  C. overview.md / test-plan.md / report.md section headers present
  D. verify gate (real sqlfluff for SQL; residual scan for code)
  E. universal residual source-SDK scan for code skills (0 hits)
  F. source markers gone / target markers present (migration correctness)
  G. behavior preservation: public API names still present in out/
  H. region retarget: code out/ contains 'ap-'; no source-region residue
  I. Python demos: py_compile syntax check on out/*.py
  J. red-item demos: red markers preserved + 'tmb-uncertain' present in out/
  K. transform.json: changes non-empty with plus/minus/level; usage recorded

Concurrent across demos. Prints per-demo results + summary.
"""
import os, re, json, sys, subprocess, time, shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

REPO = Path(__file__).resolve().parent.parent
TMB = REPO / "bin" / "tmb"
JOBS = Path(__file__).resolve().parent / ".jobs"
TIMEOUT = 600

REQUIRED_ITEM_KEYS = {"path", "language", "obj_type", "scope", "level", "change"}
UNIVERSAL_SRC = [r"\bboto3\b", r"\bbotocore\b", r"\boss2\b", r"aliyun[-_]python[-_]sdk",
                 r"com\.amazonaws", r"software\.amazon\.awssdk", r"com\.aliyun",
                 r"com\.google\.cloud", r"google\.cloud", r"com\.azure", r"com\.microsoft\.azure",
                 r"oracle\.jdbc", r"\bojdbc\b", r"\bcx_Oracle\b", r"\boracledb\b",
                 r"\baws-cpp-sdk\b", r"Aws::S3"]

DEMOS = [
  dict(name="py-boto3", skill="aws-sdk-to-tencent", kind="code",
       src=[r"\bboto3\b", r"us-east-1"], tgt=[r"qcloud_cos", r"CosS3Client"],
       api=["def upload", "def download"], py_compile=True),
  dict(name="py-oss2", skill="aliyun-sdk-to-tencent", kind="code",
       src=[r"\boss2\b", r"aliyuncs", r"cn-hangzhou"], tgt=[r"qcloud_cos"],
       api=["def upload", "def download"], py_compile=True),
  dict(name="java-aws-s3", skill="aws-sdk-to-tencent", kind="code",
       src=[r"com\.amazonaws", r"AmazonS3", r"oracle\.jdbc", r"jdbc:oracle:", r"us-east-1"],
       tgt=[r"com\.qcloud", r"COSClient", r"org\.postgresql", r"jdbc:postgresql"],
       api=["void upload", "Connection db"]),
  dict(name="cpp-aws-s3", skill="aws-sdk-to-tencent", kind="code",
       src=[r"aws/s3", r"Aws::S3", r"aws-cpp-sdk"], tgt=[r"CosAPI|CosConfig|qcloud_cos"],
       api=["void upload", "int main"]),
  dict(name="gcp-py-storage", skill="gcp-sdk-to-tencent", kind="code",
       src=[r"google\.cloud", r"storage\.Client", r"us-central1"], tgt=[r"qcloud_cos"],
       api=["def upload"], py_compile=True),
  dict(name="azure-java-blob", skill="azure-sdk-to-tencent", kind="code",
       src=[r"com\.azure", r"BlobServiceClient", r"AccountName"], tgt=[r"com\.qcloud", r"COSClient"],
       api=["void upload"]),
  dict(name="sql-oracle-pkg", skill="oracle-to-tdsql-pg-ora", kind="sql",
       src=[], tgt=[], gone=False,  # ora mode keeps Oracle syntax
       api=["PROCEDURE settle", "PACKAGE BODY"]),
  dict(name="sql-oracle-red", skill="oracle-to-tdsql-pg-ora", kind="sql",
       src=[], tgt=[], gone=False,
       red_preserved=[r"UTL_FILE"], red_uncertain=True,
       api=["PROCEDURE export_log"]),
  dict(name="sqlserver-tsproc", skill="sqlserver-to-tdsql-pg", kind="sql",
       src=[r"GETDATE\s*\(", r"ISNULL\s*\(", r"@\w+", r"TOP\s+\d+", r"#tmp", r"SET\s+NOCOUNT"],
       tgt=[r"now\s*\(", r"COALESCE\s*\(", r"LIMIT\s+\d+"], api=["report"]),
  dict(name="mysql-proc", skill="mysql-to-tdsql-pg", kind="sql",
       src=[r"\bDELIMITER\b", r"IFNULL\s*\("], tgt=[r"COALESCE\s*\("], api=["settle"]),
  # --- batch 2: cross-language + uncovered skills + embedded SQL + code-red ---
  dict(name="java-aliyun-oss", skill="aliyun-sdk-to-tencent", kind="code",
       src=[r"com\.aliyun\.oss", r"\bOSS\b", r"aliyuncs", r"cn-hangzhou"],
       tgt=[r"com\.qcloud", r"COSClient"], api=["void upload"]),
  dict(name="py-azure-blob", skill="azure-sdk-to-tencent", kind="code",
       src=[r"azure\.storage\.blob", r"BlobServiceClient", r"blob\.core\.windows\.net"],
       tgt=[r"qcloud_cos"], api=["def upload"], py_compile=True),
  dict(name="java-gcs", skill="gcp-sdk-to-tencent", kind="code",
       src=[r"com\.google\.cloud\.storage", r"\bStorage\b", r"StorageOptions"],
       tgt=[r"com\.qcloud", r"COSClient"], api=["void upload"]),
  dict(name="onprem-java-app", skill="onprem-to-tencent", kind="code",
       src=[r"jdbc:oracle:", r"oracle\.jdbc", r"\blocalhost\b", r"127\.0\.0\.1"],
       tgt=[r"jdbc:postgresql"],
       api=["Connection conn"]),
  dict(name="java8-langmod", skill="lang-modernize", kind="code",
       src=[r"javax\.", r"new\s+Integer\s*\(", r"BigDecimal\.ROUND_"],
       tgt=[r"jakarta\.", r"Integer\.valueOf", r"RoundingMode"], api=["Integer id", "roundDown"]),
  dict(name="py2-langmod", skill="lang-modernize", kind="code",
       src=[r"\bprint\s+['\"]", r"\bxrange\b", r"\biteritems\b", r"except\s+\w+\s*,\s*\w"],
       tgt=[r"\bprint\s*\(", r"\brange\b", r"\bitems\s*\(", r"except\s+\w+\s+as\s+\w"],
       api=["def counts", "def range10", "def log", "def safe"], py_compile=True),
  dict(name="oracle-pure-pkg", skill="oracle-to-tdsql-pg-pure", kind="sql",
       src=[r"\bNVL\s*\(", r"\bSYSDATE\b", r"DBMS_OUTPUT\.PUT_LINE"],
       tgt=[r"COALESCE\s*\(", r"now\s*\(", r"RAISE NOTICE"], api=["settle"]),
  dict(name="mysql-to-mysql", skill="mysql-to-tencentdb-mysql", kind="sql",
       src=[], tgt=[], gone=False, api=["settle"]),
  dict(name="sql-modernize", skill="sql-modernize-tencent", kind="sql",
       src=[r"FOR\s+\w+\s+IN\s+SELECT", r"WHERE id = r\.id"],
       tgt=[r"UPDATE\s+orders\s+SET", r"WHERE\s+settled\s*=\s*'N'"], api=["settle_all"]),
  dict(name="py-aws-multi", skill="aws-sdk-to-tencent", kind="code",
       src=[r"\bboto3\b", r"us-east-1"], tgt=[r"qcloud_cos", r"cmq"],
       api=["def upload", "def send", "def put_user"],
       red_preserved=[r"DynamoDB|dynamodb|TcaplusDB|put_item|put_user"],
       red_uncertain=True, py_compile=True),
  # --- batch 3: on-prem re-platforming (endpoint/creds retarget, object-store SDK swap) ---
  dict(name="onprem-py-app", skill="onprem-to-tencent", kind="code",
       src=[r"\blocalhost\b", r"127\.0\.0\.1", r"\bminio\b", r"Minio\s*\("],
       tgt=[r"qcloud_cos", r"CosS3Client", r"ap-[a-z]+"],
       api=["def query_orders", "def publish_order", "def cache_get",
            "def search_products", "def upload_file", "def process_task"],
       py_compile=True),
  dict(name="onprem-java-kafka", skill="onprem-to-tencent", kind="code",
       src=[r"localhost:9092"],
       tgt=[r"ap-[a-z]+", r"sasl|SASL"],
       api=["void produce", "void consume"]),
  dict(name="onprem-py-mq", skill="onprem-to-tencent", kind="code",
       src=[r"\blocalhost\b", r"127\.0\.0\.1", r"mongodb://localhost"],
       tgt=[r"os\.environ", r"<(tdmq|tencentdb|ckafka|cdb|cos)-"],
       api=["def publish_order", "def save_order", "def get_order"],
       py_compile=True),
  # --- batch 4: new-language demos (Go/JS/C#/PHP/Ruby), longer business-logic files ---
  dict(name="go-aws-order", skill="aws-sdk-to-tencent", kind="code",
       src=[r"github\.com/aws/aws-sdk-go", r"aws-sdk-go-v2", r"go-ora", r"us-east-1"],
       tgt=[r"tencentyun/cos-go-sdk-v5", r"tencentcloud-sdk-go", r"pgx|lib/pq", r"ap-[a-z]+"],
       api=["processOrder", "computeTotal", "checkInventory", "saveOrder", "uploadReceipt",
            "publishOrderEvent", "consumeOrderEvents", "markFulfilled"]),
  dict(name="js-aws-order", skill="aws-sdk-to-tencent", kind="code",
       src=[r"@aws-sdk/", r"\baws-sdk\b", r"oracledb", r"us-east-1"],
       tgt=[r"cos-nodejs-sdk-v5", r"tencentcloud-sdk-nodejs", r"\bpg\b", r"ap-[a-z]+"],
       api=["processOrder", "computeTotal", "checkInventory", "saveOrder", "uploadReceipt",
            "publishOrderEvent", "consumeOrderEvents", "getOrder"]),
  dict(name="csharp-aws-order", skill="aws-sdk-to-tencent", kind="code",
       src=[r"AWSSDK\.", r"Amazon\.S3", r"AmazonS3Client", r"AmazonSQSClient",
            r"Oracle\.ManagedDataAccess", r"OracleConnection", r"us-east-1"],
       tgt=[r"Tencent\.QCloud\.Cos", r"TencentCloudSDK", r"Npgsql", r"ap-[a-z]+"],
       api=["ProcessOrder", "ComputeTotal", "CheckInventory", "SaveOrder", "UploadReceipt",
            "PublishOrderEvent", "ConsumeOrderEvents"]),
  dict(name="php-aws-order", skill="aws-sdk-to-tencent", kind="code",
       src=[r"aws/aws-sdk-php", r"Aws\\S3", r"Aws\\Sqs", r"oci_connect", r"us-east-1"],
       tgt=[r"Qcloud\\Cos", r"TencentCloud\\Cmq", r"pgsql|PDO_PGSQL", r"ap-[a-z]+"],
       api=["process_order", "compute_total", "check_inventory", "save_order",
            "upload_receipt", "publish_order_event", "consume_order_events"]),
  dict(name="ruby-aws-order", skill="aws-sdk-to-tencent", kind="code",
       src=[r"aws-sdk-s3", r"Aws::S3::", r"aws-sdk-sqs", r"Aws::SQS::", r"ruby-oci8", r"\bOCI8\b", r"us-east-1"],
       tgt=[r"tencentcloud-sdk-ruby", r"\bpg\b", r"ap-[a-z]+"],
       api=["process_order", "compute_total", "check_inventory", "save_order",
            "upload_receipt", "publish_order_event", "consume_order_events"]),
  # --- batch 5: containerize + microservice decomposition (additive / structural) ---
  dict(name="java-springboot", skill="containerize-tencent", kind="code",
       src=[],
       tgt=[r"ccr\.ccs\.tencentyun\.com", r"FROM\s+maven"],
       api=["getOrders"],
       creates_min=3),   # Dockerfile + >=2 k8s manifests (verify gate checks Deployment+Service)
  dict(name="java-monolith", skill="monolith-to-microservices", kind="code",
       src=[],
       tgt=[r"openapi|RestClient|RestTemplate|WebClient"],
       api=["placeOrder", "charge", "check"],
       creates_min=3),    # per-service build files + contracts (verify gate checks >=2 services, no cross-import)
]

OV_SECTIONS = ["Project snapshot", "Compatibility grading", "Risk profile", "Migration recommendation"]
TP_SECTIONS = ["Build verification", "Automated tests", "Regression checkpoints", "Smoke checklist", "Rollback plan"]
RP_SECTIONS = ["Overview", "Change list"]


def grep_out(out_root, patterns):
    hits = {p: [] for p in patterns}; total = 0; texts = {}
    if not out_root.exists():
        return hits, total, texts
    for dp, dn, fn in os.walk(out_root):
        if "__pycache__" in dp or ".git" in dp:
            continue
        for f in fn:
            if f.endswith((".pyc", ".class", ".o")):
                continue
            p = os.path.join(dp, f)
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            texts[os.path.relpath(p, out_root)] = txt
            for pat in patterns:
                for m in re.finditer(pat, txt):
                    hits[pat].append(os.path.relpath(p, out_root)); total += 1
    return hits, total, texts


def has_any(texts, patterns):
    return any(re.search(p, t) for t in texts.values() for p in patterns)


def strip_tmb_uncertain(txt):
    """Drop tmb-uncertain preserve-verbatim blocks + inline markers so the
    residual source-marker scan does not flag the red-risk explanation text,
    which legitimately names the original tech (e.g. a comment explaining
    why an Azure credential model has no Tencent equivalent). Mirrors the
    `gone=False` exemption red demos already get."""
    out, skip_block = [], False
    for ln in txt.splitlines():
        s = ln.strip()
        if "tmb-uncertain" in s:
            out.append("")
            if "preserve verbatim" in s:
                skip_block = True
            continue
        if skip_block:
            if s.startswith("#") or s.startswith("//") or s.startswith("*"):
                out.append("")
                continue
            skip_block = False
        out.append(ln)
    return "\n".join(out)


def residual_hits(out_root, patterns):
    """Count pattern hits in out/, with tmb-uncertain blocks stripped so red-risk
    explanation comments don't register as residual source markers."""
    total = 0
    if not out_root.exists():
        return total
    for dp, dn, fn in os.walk(out_root):
        if "__pycache__" in dp or ".git" in dp:
            continue
        for f in fn:
            if f.endswith((".pyc", ".class", ".o")):
                continue
            p = os.path.join(dp, f)
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            cleaned = strip_tmb_uncertain(txt)
            for pat in patterns:
                total += len(re.findall(pat, cleaned))
    return total


def run_one(demo):
    name = demo["name"]; skill = demo["skill"]
    demo_path = REPO / "test" / name
    job = JOBS / name
    if job.exists():
        shutil.rmtree(job)
    t0 = time.time()
    try:
        r = subprocess.run(["python3", str(TMB), "run", str(demo_path), "-r", skill, "-o", str(job)],
                           capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return name, "FAIL", ["timeout"], {}, 0
    dt = time.time() - t0
    fails = []; info = {"exit": r.returncode, "time": round(dt, 1)}

    # A. deliverables
    for f in ["overview.md", "plan.json", "plan.md", "test-plan.md", "report.md", "transform.json"]:
        if not (job / f).exists():
            fails.append(f"missing {f}")
    out_root = job / "out"
    if not out_root.exists():
        fails.append("missing out/")
    info["out"] = out_root.exists()

    # B. plan.json structure
    pj = None
    if (job / "plan.json").exists():
        try:
            pj = json.loads((job / "plan.json").read_text())
            info["recipe"] = pj.get("recipe", "")
            if pj.get("recipe") != skill:
                fails.append(f"plan recipe={pj.get('recipe')} != {skill}")
            info["items"] = len(pj.get("items", []))
            info["risks"] = len(pj.get("risks", []))
            info["bc"] = len(pj.get("build_changes", []))
            if not pj.get("scope"):
                fails.append("plan missing scope")
            for it in pj.get("items", []):
                miss = REQUIRED_ITEM_KEYS - set(it.keys())
                if miss:
                    fails.append(f"item {it.get('path','?')} missing {miss}")
                if it.get("level") not in ("blue", "green", "red"):
                    fails.append(f"item {it.get('path','?')} bad level {it.get('level')}")
            for rk in pj.get("risks", []):
                if rk.get("level") != "red":
                    fails.append(f"risk not red: {rk.get('point','?')}")
            if (demo["kind"] == "code" and demo["skill"] not in ("lang-modernize", "onprem-to-tencent",
                                                                 "containerize-tencent",
                                                                 "monolith-to-microservices")
                    and not pj.get("build_changes")):
                fails.append("code skill: no build_changes (dep switch missing)")
            if not pj.get("items") and not pj.get("risks") and not pj.get("creates"):
                fails.append("plan has no items, no risks, and no creates")
            if demo.get("creates_min"):
                n_creates = len(pj.get("creates", []))
                info["creates"] = n_creates
                if n_creates < demo["creates_min"]:
                    fails.append(f"plan has {n_creates} creates[] (expected >={demo['creates_min']})")
        except Exception as e:
            fails.append(f"plan.json invalid: {e}")

    # C. doc sections
    for fname, sections in [("overview.md", OV_SECTIONS), ("test-plan.md", TP_SECTIONS), ("report.md", RP_SECTIONS)]:
        p = job / fname
        if p.exists():
            txt = p.read_text(errors="ignore")
            for s in sections:
                if s not in txt:
                    fails.append(f"{fname} missing section '{s}'")

    # gather out texts
    _, _, texts = grep_out(out_root, [])

    # D + E + F. verify / residual / markers
    if (job / "transform.json").exists():
        try:
            st = json.loads((job / "transform.json").read_text())
            v = st.get("verify", {})
            info["verify"] = "PASS" if v.get("ok") else "FAIL"
            info["verify_skip"] = v.get("skipped", False)
            if not v.get("ok") and not v.get("skipped"):
                fails.append(f"verify gate FAIL: {(v.get('output') or '')[:120]}")
            # K. changes
            chs = st.get("changes", [])
            info["changes"] = len(chs)
            if not chs:
                fails.append("transform.json: no changes recorded")
            for c in chs:
                if "level" not in c or "plus" not in c or "minus" not in c:
                    fails.append(f"change {c.get('path','?')} missing fields")
            usage = st.get("usage", {})
            info["tokens_in"] = usage.get("in", 0)
        except Exception as e:
            fails.append(f"transform.json invalid: {e}")

    if texts:
        # E. universal residual source-SDK scan (code only)
        if demo["kind"] == "code":
            univ_total = residual_hits(out_root, UNIVERSAL_SRC)
            info["univ_src"] = univ_total
            if univ_total > 0:
                fails.append(f"universal residual source-SDK: {univ_total} hits")
        # F. source markers gone / target present
        if demo.get("src"):
            st_total = residual_hits(out_root, demo["src"])
            info["src_hits"] = st_total
            if demo.get("gone", True) and st_total > 0:
                fails.append(f"source markers remain: {st_total}")
        if demo.get("tgt"):
            if not has_any(texts, demo["tgt"]):
                fails.append("no target markers in out/")
            else:
                info["tgt_hits"] = sum(len(re.findall(p, t)) for t in texts.values() for p in demo["tgt"])
        # H. region retarget (only the 4 source-cloud SDK skills; onprem DB retarget uses host, not region)
        if demo["skill"] in ("aws-sdk-to-tencent", "azure-sdk-to-tencent",
                             "gcp-sdk-to-tencent", "aliyun-sdk-to-tencent"):
            if not has_any(texts, [r"\bap-[a-z]+", r"COS_REGION", r"TENCENTCLOUD_REGION",
                                   r"Region\s*=", r"region\s*=\s*os\.environ"]):
                fails.append("cloud code out/ has no Tencent region (ap-* / COS_REGION / TENCENTCLOUD_REGION)")
        # G. behavior preservation (API names)
        for api in demo.get("api", []):
            if not has_any(texts, [re.escape(api)]):
                fails.append(f"API name not preserved: '{api}'")
        # J. red-item preservation
        if demo.get("red_preserved"):
            if not has_any(texts, demo["red_preserved"]):
                fails.append(f"red marker not preserved: {demo['red_preserved']}")
        if demo.get("red_uncertain"):
            if not has_any(texts, [r"tmb-uncertain"]):
                fails.append("red item: no tmb-uncertain marker in out/")

    # I. python syntax check
    if demo.get("py_compile") and out_root.exists():
        for dp, dn, fn in os.walk(out_root):
            for f in fn:
                if f.endswith(".py"):
                    cr = subprocess.run(["python3", "-m", "py_compile", os.path.join(dp, f)],
                                        capture_output=True, text=True, timeout=60)
                    if cr.returncode != 0:
                        fails.append(f"py_compile {f}: {cr.stderr.strip()[:120]}")

    status = "PASS" if not fails else "FAIL"
    return name, status, fails, info, dt


def main():
    JOBS.mkdir(parents=True, exist_ok=True)
    workers = int(os.environ.get("TMB_TEST_WORKERS", "3"))
    print(f"running {len(DEMOS)} demos (thorough) with {workers} workers...\n")
    results = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(run_one, d): d["name"] for d in DEMOS}
        for fu in as_completed(futs):
            name, status, fails, info, dt = fu.result()
            results.append((name, status, fails, info, dt))
            tag = "PASS" if status == "PASS" else "FAIL"
            print(f"[{tag}] {name:20} {dt:5.1f}s exit={info.get('exit')} "
                  f"verify={info.get('verify','-')} items={info.get('items','-')} "
                  f"bc={info.get('bc','-')} changes={info.get('changes','-')} "
                  f"univ={info.get('univ_src','-')} src={info.get('src_hits','-')} "
                  f"tgt={info.get('tgt_hits','-')} tok_in={info.get('tokens_in','-')}")
            for fl in fails:
                print(f"        - {fl}")
    results.sort(key=lambda r: r[0])
    npass = sum(1 for r in results if r[1] == "PASS")
    print(f"\n=== SUMMARY: {npass}/{len(results)} passed ===")
    for name, status, fails, info, dt in results:
        print(f"  {status:4} {name}")
    return 0 if npass == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())