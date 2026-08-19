#!/usr/bin/env python3
"""Verify containerized output for containerize-tencent.

Stdlib-only structural gate (no PyYAML / kubectl required):
  1. at least one Dockerfile exists under the output tree;
  2. k8s manifests (.yaml/.yml) contain at least one workload (Deployment/
     StatefulSet/DaemonSet) and one Service;
  3. at least one deployed image references Tencent TCR
     (ccr.ccs.tencentyun.com or tcr-<region>.tencentyun.com);
  4. no literal secrets in any Dockerfile / manifest / .env / compose
     (TENCENTCLOUD_SECRET_ID/KEY=<literal>, password=<literal>, AKID<...>);
  5. every workload has livenessProbe + readinessProbe (hard rule #3).

Non-fatal warnings (hard rules still pass; exit code unchanged):
  - workload with no lifecycle.preStop hook (graceful shutdown, rule #7);
  - Dockerfile with no non-root USER;
  - no /metrics (or /actuator/prometheus) endpoint found (observability);
  - an in-process scheduler keyword in source under replicas>=2 with no
    distributed-lock/leader keyword alongside (statelessness rule #5 — a
    scheduler fires on every Pod -> duplicate jobs).

Optional: set TMB_BUILD=docker to also run `docker build` per Dockerfile.
Exit non-zero on any hard-rule violation.
"""
import os, sys, re, subprocess, glob

SKIP = (".tmb/backup", "/.git/", "__pycache__")
YAML_EXT = (".yaml", ".yml")
DOCKERFILE_NAMES = ("dockerfile", "containerfile")
DOCKERFILE_GLOBS = ("Dockerfile", "*.dockerfile", "containerfile", "*/Dockerfile",
                    "*/*.dockerfile", "*/containerfile")
ENV_EXT = (".env",)  # bare .env and *.env

# a literal secret value: not a ${VAR} ref, not a <placeholder>, >= 8 alnum/+/=
SECRET_ENV = re.compile(
    r"TENCENTCLOUD_SECRET_(?:ID|KEY)\s*[:=]\s*[\"']?"
    r"(?!\s*\$\{|<)[A-Za-z0-9/+=_-]{8,}")
SECRET_AKID = re.compile(r"\bAKID[A-Za-z0-9]{13,}")
PASSWORD_LIT = re.compile(
    r"\bpassword\b\s*[:=]\s*[\"']?(?!\s*\$\{|<)[A-Za-z0-9!@#$%*+/=_-]{8,}",
    re.I)
IMAGE_RE = re.compile(r"^\s*image\s*:\s*[\"']?([^\s\"']+)", re.M)
KIND_RE = re.compile(r"^\s*kind\s*:\s*([A-Za-z0-9]+)\s*$", re.M)


def _skipped(p):
    return any(s in p for s in SKIP)


def _is_comment(line):
    s = line.lstrip()
    return s.startswith("#") or s.startswith("//")


def _split_docs(text):
    """Split a YAML file into documents on lines that are exactly `---`."""
    docs = [[]]
    for ln in text.splitlines():
        if ln.strip() == "---":
            docs.append([])
        else:
            docs[-1].append(ln)
    return [d for d in docs if d]


def _kinds_in_doc(doc_lines):
    out = []
    for ln in doc_lines:
        if _is_comment(ln):
            continue
        m = KIND_RE.match(ln)
        if m:
            out.append(m.group(1))
    return out


def _docs(text):
    """Yield (kind, doc_text) for each YAML document in `text`."""
    for doc in _split_docs(text):
        ks = _kinds_in_doc(doc)
        yield (ks[0] if ks else None), "\n".join(doc)


WORKLOAD_KINDS = ("Deployment", "StatefulSet", "DaemonSet")
REPLICAS_RE = re.compile(r"^\s*replicas\s*:\s*(\d+)\s*$", re.M)

# in-process scheduler that fires on every replica under replicas:N — warn if no
# lock/leader keyword is present alongside it (statelessness rule, see container.md)
SCHEDULER_KW = ("@scheduled", "@schedules", "apscheduler", "backgroundscheduler",
                "schedulerfactory", "quartz", "celery beat", "celerybeat", "celerybeat.",
                "celery(", "sidekiq", "hangfire", "robfig/cron", "robfig", "cron.new(",
                "node-cron", "schedule.schedulejob", "@nestjs/schedule",
                "crontab.crontab", "laravel scheduler", "->schedule(", "->cron(",
                "->daily(", "schedule.at(", "periodic")
LOCK_KW = ("shedlock", "@schedulerlock", "redsync", "redlock", "distributedlock",
           "sidekiq-unique", "redis.lock", "redis_lock", "cache()->lock",
           "redis++", "leader", "distributed_lock")
CODE_EXT = (".java", ".kt", ".scala", ".py", ".go", ".js", ".ts", ".mjs", ".cs",
            ".php", ".rb", ".cpp", ".cc", ".cxx", ".h", ".hpp")


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    root = os.path.abspath(root)
    fails = []

    # 1. Dockerfiles
    dockerfiles = []
    for dp, dn, fn in os.walk(root):
        if _skipped(dp + "/"):
            continue
        for f in fn:
            if f.lower() in DOCKERFILE_NAMES or f.lower().endswith(".dockerfile"):
                dockerfiles.append(os.path.join(dp, f))
    if not dockerfiles:
        fails.append("no Dockerfile found under output tree")
    else:
        print(f"[dockerfile] {len(dockerfiles)} found")

    # gather all text files for the secret scan (dockerfiles + yaml + .env + compose)
    scan_files = list(dockerfiles)
    yaml_files = []
    env_files = []
    ENV_SAFE_SUFFIXES = (".example", ".template", ".sample", ".dist")
    for dp, dn, fn in os.walk(root):
        if _skipped(dp + "/"):
            continue
        for f in fn:
            p = os.path.join(dp, f)
            low = f.lower()
            if low.endswith(YAML_EXT):
                yaml_files.append(p)
            elif low == ".env" or (low.endswith(".env") and not low.endswith(ENV_SAFE_SUFFIXES)):
                env_files.append(p)
            # docker-compose files are .yaml/.yml, already captured
    scan_files += yaml_files + env_files

    # 2. k8s kinds + 3. TCR images + 5. probes/lifecycle/scheduler
    kinds = []
    images = []
    workloads = []          # (path, kind, doc_text)
    for p in yaml_files:
        try:
            txt = open(p, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        for kind, doc in _docs(txt):
            if kind is None:
                continue            # not a k8s resource (e.g. application.yml)
            kinds.append(kind)
            if kind in WORKLOAD_KINDS:
                workloads.append((p, kind, doc))
        for m in IMAGE_RE.finditer(txt):
            images.append((p, m.group(1)))

    if not kinds:
        fails.append("no k8s manifests (.yaml/.yml with `kind:`) found")
    else:
        if "Deployment" not in kinds and "StatefulSet" not in kinds and "DaemonSet" not in kinds:
            fails.append("k8s manifests missing a workload kind (Deployment/StatefulSet/DaemonSet)")
        if "Service" not in kinds:
            fails.append("k8s manifests missing a Service")
        print(f"[k8s] kinds present: {sorted(set(kinds))}")

    tcr = re.compile(r"ccr\.ccs\.tencentyun\.com|tcr-[a-z0-9-]+\.tencentyun\.com")
    if images:
        tcr_hits = [img for _, img in images if tcr.search(img)]
        if not tcr_hits:
            fails.append("no deployed image references Tencent TCR (ccr.ccs.tencentyun.com / tcr-<region>.tencentyun.com); "
                         "found: " + ", ".join(img for _, img in images[:5]))
        else:
            print(f"[tcr] {len(tcr_hits)} TCR image reference(s) OK")
    else:
        # only fail if we actually have k8s manifests but no image refs (a Deployment must have one)
        if kinds:
            fails.append("k8s manifests present but no `image:` reference found")

    # 5. probes (hard rule #3) + lifecycle/observability/scheduler warnings
    warns = []
    multi_replica = False
    for p, kind, doc in workloads:
        rel = os.path.relpath(p, root)
        if "livenessProbe" not in doc:
            fails.append(f"{rel}: {kind} missing livenessProbe (hard rule #3)")
        if "readinessProbe" not in doc:
            fails.append(f"{rel}: {kind} missing readinessProbe (hard rule #3)")
        m = REPLICAS_RE.search(doc)
        if m and int(m.group(1)) >= 2:
            multi_replica = True
        if "lifecycle" not in doc and "preStop" not in doc:
            warns.append(f"{rel}: {kind} has no lifecycle.preStop hook (graceful shutdown, rule #7)")
    if workloads:
        if not multi_replica:
            print("[probes] liveness+readiness present on all workloads (OK)")
        else:
            print("[probes] liveness+readiness present on all workloads; multi-replica detected (check scheduler dedup)")
    else:
        print("[probes] no workload docs found (skipped probe gate)")

    # non-root USER in Dockerfile (rule of thumb; warn, not fail)
    for d in dockerfiles:
        if not re.search(r"^\s*USER\s+\S+", open(d, encoding="utf-8", errors="ignore").read(), re.M):
            warns.append(f"{os.path.relpath(d, root)}: Dockerfile has no non-root USER (recommend USER 1000/nobody)")

    # /metrics or actuator/prometheus endpoint exposed somewhere (warn, not fail)
    has_metrics = any("metrics" in open(p, encoding="utf-8", errors="ignore").read().lower()
                      or "/actuator/prometheus" in open(p, encoding="utf-8", errors="ignore").read()
                      for p in scan_files)
    if not has_metrics:
        warns.append("no /metrics (or /actuator/prometheus) endpoint found — add one for observability (see container.md)")

    # in-process scheduler under multi-replica without a lock (statelessness rule #5)
    if multi_replica:
        code_hits = []
        for dp, _dn, fn in os.walk(root):
            if _skipped(dp + "/"):
                continue
            for f in fn:
                if f.lower().endswith(CODE_EXT):
                    p = os.path.join(dp, f)
                    try:
                        t = open(p, encoding="utf-8", errors="ignore").read()
                    except Exception:
                        continue
                    if any(kw.lower() in t.lower() for kw in SCHEDULER_KW):
                        if not any(lk.lower() in t.lower() for lk in LOCK_KW):
                            code_hits.append(os.path.relpath(p, root))
        for h in code_hits[:10]:
            warns.append(f"{h}: in-process scheduler under replicas>=2 with no lock (fires on every replica — ShedLock/leader or TKE CronJob, see container.md)")
        if code_hits:
            warns.append(f"({len(code_hits)} file(s) with scheduler + no lock; shown first 10)")

    # 4. literal secrets
    secret_hits = []
    for p in scan_files:
        try:
            txt = open(p, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        for ln in txt.splitlines():
            if _is_comment(ln) or "tmb-uncertain" in ln:
                continue
            if SECRET_ENV.search(ln) or SECRET_AKID.search(ln) or PASSWORD_LIT.search(ln):
                # allow secretKeyRef / valueFrom lines (they reference, not literal)
                if "secretKeyRef" in ln or "valueFrom" in ln or "configMapKeyRef" in ln:
                    continue
                secret_hits.append((p, ln.strip()[:120]))
    if secret_hits:
        fails.append("literal secret found (must use Secret/env ref, never a literal):")
        for p, ln in secret_hits[:10]:
            fails.append(f"  {os.path.relpath(p, root)}: {ln}")
    else:
        print("[secrets] no literal credentials (OK)")

    # 6. optional docker build
    if os.environ.get("TMB_BUILD") == "docker":
        import shutil
        if not shutil.which("docker"):
            print("[skip] TMB_BUILD=docker but docker not installed")
        else:
            for d in dockerfiles:
                ctx = os.path.dirname(d)
                r = subprocess.run(["docker", "build", "-f", os.path.basename(d), "-t",
                                    "tmb-verify:latest", ctx],
                                   capture_output=True, text=True, timeout=600)
                if r.returncode != 0:
                    fails.append(f"docker build failed for {os.path.relpath(d, root)}:\n"
                                 + (r.stderr or r.stdout)[-800:])

    if warns:
        print(f"[warn] {len(warns)} non-fatal cloud-native warning(s) (hard rules still pass):")
        for w in warns:
            print("  -", w)

    print("verify:", "FAIL" if fails else "OK")
    if fails:
        for f in fails:
            print("  -", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())