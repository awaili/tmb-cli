"""tmb creates[] (additive net-new files) + base_guide + the two new skills'
verify gates. Offline, deterministic (mocked LLM / subprocess to verify.py)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tmb import transform, skills as sk_mod

REPO = Path(__file__).resolve().parent.parent.parent


# --- helpers -------------------------------------------------------------

DOCKERFILE = (
    "FROM maven:3.9-eclipse-temurin-21 AS builder\n"
    "COPY . /src\n"
    "WORKDIR /src\n"
    "RUN mvn -q -o package -DskipTests\n"
    "FROM eclipse-temurin:21-jre\n"
    "COPY --from=builder /src/target/*.jar /app/app.jar\n"
    "EXPOSE 8080\n"
    "USER 1000\n"
    "ENTRYPOINT [\"java\",\"-jar\",\"/app/app.jar\"]\n"
)

DEPLOY_YAML = (
    "apiVersion: apps/v1\n"
    "kind: Deployment\n"
    "metadata:\n  name: order-svc\n"
    "spec:\n  replicas: 2\n"
    "  template:\n    spec:\n      containers:\n      - name: order-svc\n"
    "        image: ccr.ccs.tencentyun.com/ns/order-svc:1.0.0\n"
    "        env:\n        - name: TENCENTCLOUD_SECRET_KEY\n"
    "          valueFrom:\n            secretKeyRef: {name: tencent-secret, key: SecretKey}\n"
    "        livenessProbe: {httpGet: {path: /actuator/health, port: 8080}}\n"
    "        readinessProbe: {httpGet: {path: /actuator/health, port: 8080}}\n"
)

SERVICE_YAML = (
    "apiVersion: v1\n"
    "kind: Service\n"
    "metadata:\n  name: order-svc\n"
    "spec:\n  selector: {app: order-svc}\n  ports: [{port: 80, targetPort: 8080}]\n"
)

APPYML = (
    "server:\n  port: ${PORT:8080}\n"
    "spring:\n  datasource:\n    url: ${DB_URL}\n    password: ${DB_PASS}\n"
)


def _canned(user, tmp_path, out_dir):
    """Return canned file content keyed off the `File: <path>` line; works for
    both the transform (04) and create (04b) prompts."""
    import re
    m = re.search(r"File: ([\w./-]+)", user)
    rel = m.group(1) if m else "unknown"
    if "ERROR_LOG" in user:           # heal prompt
        return f"# healed {rel}\n", {"prompt_tokens": 1, "completion_tokens": 1}
    table = {
        "Dockerfile": DOCKERFILE,
        "k8s/deployment.yaml": DEPLOY_YAML,
        "k8s/service.yaml": SERVICE_YAML,
        "src/main/resources/application.yml": APPYML,
    }
    return table.get(rel, f"# created {rel}\nNEW = 1\n"), \
        {"prompt_tokens": 2, "completion_tokens": 3}


def _java_app(root):
    """A small Spring Boot-ish Java source tree to containerize."""
    (root / "src/main/java/com/x").mkdir(parents=True)
    (root / "src/main/java/com/x/App.java").write_text(
        "package com.x;\npublic class App { public static void main(String[] a){} }\n")
    (root / "src/main/resources").mkdir(parents=True)
    (root / "src/main/resources/application.yml").write_text(
        "server:\n  port: 8080\nspring:\n  datasource:\n    url: jdbc:postgresql://localhost/db\n")
    (root / "pom.xml").write_text(
        "<project><groupId>com.x</groupId><artifactId>app</artifactId>"
        "<version>1.0</version><properties><java.version>21</java.version></properties></project>")
    return root


def _container_plan():
    return {
        "recipe": "containerize-tencent",
        "target": "Tencent TKE + TCR",
        "scope": ["application"],
        "strategy": "externalize config, add Dockerfile + k8s manifests",
        "order": ["deps", "source", "creates", "tests"],
        "build_changes": [],
        "items": [
            {"path": "src/main/resources/application.yml", "language": "config",
             "obj_type": "embedded", "scope": "application", "level": "green",
             "change": "server.port -> ${PORT:8080}; url -> ${DB_URL}"},
        ],
        "creates": [
            {"path": "Dockerfile", "language": "dockerfile", "kind": "containerfile",
             "scope": "application", "level": "green",
             "change": "multi-stage maven build, jre21 runtime, healthcheck"},
            {"path": "k8s/deployment.yaml", "language": "yaml", "kind": "k8s-manifest",
             "scope": "application", "level": "green",
             "change": "Deployment image TCR env from Secret probes"},
            {"path": "k8s/service.yaml", "language": "yaml", "kind": "k8s-manifest",
             "scope": "application", "level": "green",
             "change": "Service ClusterIP"},
        ],
        "risks": [],
        "heal": {},
    }


# --- base_guide + domain-guide injection ----------------------------------

def test_base_guide_always_prepended():
    skill = sk_mod.get_skill("containerize-tencent")
    assert skill is not None
    # base_guide parsed from frontmatter
    assert skill["fm"].get("base_guide") == "domains/container.md"
    # always injected for any language, including a language with no matching
    # domain file (e.g. a Dockerfile create)
    txt = sk_mod.domain_guide_text(skill, language="dockerfile")
    assert "TKE" in txt and "TCR" in txt          # base guide present
    # no per-language guide for "dockerfile" -> only the base
    assert "Domain guide — Java" not in txt
    # for a real source language, base + that language's guide
    jtxt = sk_mod.domain_guide_text(skill, language="java")
    assert "TKE" in jtxt and "Domain guide — Java" in jtxt


def test_base_guide_absent_for_old_skills():
    """Existing skills have no base_guide -> injection unchanged (back-compat):
    the container base guide's distinctive header is NOT injected for them."""
    skill = sk_mod.get_skill("aws-sdk-to-tencent")
    assert not skill["fm"].get("base_guide")
    jtxt = sk_mod.domain_guide_text(skill, language="java")
    assert "Domain guide — Java" in jtxt
    assert "Domain guide — Containerize onto Tencent TKE" not in jtxt


# --- transform creates[] end-to-end (mocked LLM, real verify gate) ---------

def test_transform_creates_new_files_and_verifies(tmp_path, monkeypatch):
    skill = sk_mod.get_skill("containerize-tencent")
    src = _java_app(tmp_path / "app")
    plan = _container_plan()
    out_dir = tmp_path / "job"
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _canned(user, tmp_path, out_dir))

    state = transform.run(src, skill, out_dir, plan, model="x", verbose=False)

    # net-new files were generated under out/ (they do not exist in source)
    assert (out_dir / "out" / "Dockerfile").exists()
    assert "FROM maven" in (out_dir / "out" / "Dockerfile").read_text()
    assert (out_dir / "out" / "k8s" / "deployment.yaml").exists()
    assert (out_dir / "out" / "k8s" / "service.yaml").exists()
    # existing config file rewritten in place (item)
    appyml = (out_dir / "out" / "src" / "main" / "resources" / "application.yml").read_text()
    assert "${PORT:8080}" in appyml

    # the real containerize verify gate passes on the generated tree
    assert state["verify"]["ok"] is True, state["verify"]["output"][:800]
    # creates recorded as green changes
    created_paths = {c["path"] for c in state["changes"]}
    assert "Dockerfile" in created_paths
    assert "k8s/deployment.yaml" in created_paths


def test_transform_creates_applied_back_to_source(tmp_path, monkeypatch):
    """--apply must copy net-new created files back into the source tree."""
    skill = sk_mod.get_skill("containerize-tencent")
    src = _java_app(tmp_path / "app")
    plan = _container_plan()
    out_dir = tmp_path / "job"
    monkeypatch.setattr("tmb.fsutil.BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _canned(user, tmp_path, out_dir))

    state = transform.run(src, skill, out_dir, plan,
                           apply=True, model="x", verbose=False)
    assert state["applied"] is True
    # the new Dockerfile now exists in the source tree
    assert (src / "Dockerfile").exists()
    assert "FROM maven" in (src / "Dockerfile").read_text()
    assert (src / "k8s" / "deployment.yaml").exists()


def test_transform_create_of_existing_file_refines_in_place(tmp_path, monkeypatch):
    """A creates[] entry whose path already exists in source is refined in place
    via the transform prompt (not regenerated from scratch)."""
    skill = sk_mod.get_skill("containerize-tencent")
    src = _java_app(tmp_path / "app")
    # pre-existing Dockerfile in source -> should be rewritten (transform path)
    (src / "Dockerfile").write_text("FROM ubuntu:latest\nRUN apt-get install x\n")
    plan = _container_plan()
    out_dir = tmp_path / "job"
    monkeypatch.setattr("tmb.transform.llm.ask",
                        lambda system, user, **kw: _canned(user, tmp_path, out_dir))

    state = transform.run(src, skill, out_dir, plan, model="x", verbose=False)
    out_df = (out_dir / "out" / "Dockerfile").read_text()
    assert "FROM maven" in out_df          # refined, not the old ubuntu one
    assert state["verify"]["ok"] is True


# --- verify gates directly (subprocess, no LLM) --------------------------

def _run_verify(skill_id, tree):
    vscript = REPO / "skills" / skill_id / "scripts" / "verify.py"
    r = subprocess.run([sys.executable, str(vscript), str(tree)],
                       capture_output=True, text=True, timeout=120)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def test_containerize_verify_pass_good_tree(tmp_path):
    tree = tmp_path / "out"
    (tree / "k8s").mkdir(parents=True)
    (tree / "Dockerfile").write_text(DOCKERFILE)
    (tree / "k8s" / "deployment.yaml").write_text(DEPLOY_YAML)
    (tree / "k8s" / "service.yaml").write_text(SERVICE_YAML)
    rc, out = _run_verify("containerize-tencent", tree)
    assert rc == 0, out


def test_containerize_verify_fails_no_service(tmp_path):
    tree = tmp_path / "out"
    (tree / "k8s").mkdir(parents=True)
    (tree / "Dockerfile").write_text(DOCKERFILE)
    (tree / "k8s" / "deployment.yaml").write_text(DEPLOY_YAML)
    rc, out = _run_verify("containerize-tencent", tree)
    assert rc != 0
    assert "missing a Service" in out


def test_containerize_verify_fails_non_tcr_image(tmp_path):
    tree = tmp_path / "out"
    (tree / "k8s").mkdir(parents=True)
    (tree / "Dockerfile").write_text(DOCKERFILE)
    bad = DEPLOY_YAML.replace(
        "ccr.ccs.tencentyun.com/ns/order-svc:1.0.0", "nginx:latest")
    (tree / "k8s" / "deployment.yaml").write_text(bad)
    (tree / "k8s" / "service.yaml").write_text(SERVICE_YAML)
    rc, out = _run_verify("containerize-tencent", tree)
    assert rc != 0
    assert "Tencent TCR" in out


def test_containerize_verify_fails_literal_secret(tmp_path):
    tree = tmp_path / "out"
    (tree / "k8s").mkdir(parents=True)
    bad_df = "FROM eclipse-temurin:21-jre\nENV TENCENTCLOUD_SECRET_KEY=AKIDabcdefghijklmnopqrstuvwxyz\nCMD [\"x\"]\n"
    (tree / "Dockerfile").write_text(bad_df)
    (tree / "k8s" / "deployment.yaml").write_text(DEPLOY_YAML)
    (tree / "k8s" / "service.yaml").write_text(SERVICE_YAML)
    rc, out = _run_verify("containerize-tencent", tree)
    assert rc != 0
    assert "literal secret" in out


def test_containerize_verify_warns_scheduler_under_replicas(tmp_path):
    """An in-process scheduler under replicas>1 is a non-fatal warning (would
    fire on every Pod); the gate still passes (rc=0) but prints the warning."""
    tree = tmp_path / "out"
    (tree / "k8s").mkdir(parents=True)
    (tree / "src").mkdir()
    (tree / "Dockerfile").write_text(DOCKERFILE)
    (tree / "k8s" / "deployment.yaml").write_text(
        DEPLOY_YAML.replace("replicas: 2", "replicas: 3"))
    (tree / "k8s" / "service.yaml").write_text(SERVICE_YAML)
    (tree / "src" / "S.java").write_text(
        "package com.x;\npublic class S { @Scheduled(fixedRate=1000) void run(){} }\n")
    rc, out = _run_verify("containerize-tencent", tree)
    assert rc == 0                       # warning only, not a hard fail
    assert "in-process scheduler" in out


def test_containerize_verify_fails_missing_probes(tmp_path):
    """A Deployment without livenessProbe/readinessProbe fails the hard rule #3 gate."""
    tree = tmp_path / "out"
    (tree / "k8s").mkdir(parents=True)
    no_probe = DEPLOY_YAML.replace(
        "        livenessProbe: {httpGet: {path: /actuator/health, port: 8080}}\n"
        "        readinessProbe: {httpGet: {path: /actuator/health, port: 8080}}\n",
        "")
    (tree / "Dockerfile").write_text(DOCKERFILE)
    (tree / "k8s" / "deployment.yaml").write_text(no_probe)
    (tree / "k8s" / "service.yaml").write_text(SERVICE_YAML)
    rc, out = _run_verify("containerize-tencent", tree)
    assert rc != 0
    assert "livenessProbe" in out and "readinessProbe" in out


def test_containerize_verify_no_scheduler_warn_with_lock(tmp_path):
    """A scheduler with a lock keyword present -> no scheduler-dup warning."""
    tree = tmp_path / "out"
    (tree / "k8s").mkdir(parents=True)
    (tree / "src").mkdir()
    (tree / "Dockerfile").write_text(DOCKERFILE)
    (tree / "k8s" / "deployment.yaml").write_text(DEPLOY_YAML)   # replicas: 2
    (tree / "k8s" / "service.yaml").write_text(SERVICE_YAML)
    (tree / "src" / "S.java").write_text(
        "package com.x;\n"
        "import net.javacrumbs.shedlock.spring.annotation.SchedulerLock;\n"
        "public class S {\n"
        "  @Scheduled @SchedulerLock(name=\"x\") void run(){}\n"
        "}\n")
    rc, out = _run_verify("containerize-tencent", tree)
    assert rc == 0
    assert "no lock" not in out.lower()


def test_microservice_verify_pass_two_services(tmp_path):
    tree = tmp_path / "out"
    for svc, pkg in (("order-svc", "orders"), ("billing-svc", "billing")):
        d = tree / svc / "src/main/java/com/x" / pkg
        d.mkdir(parents=True)
        (tree / svc / "pom.xml").write_text("<project/>")
        (d / "App.java").write_text(f"package com.x.{pkg};\npublic class App {{}}\n")
    rc, out = _run_verify("monolith-to-microservices", tree)
    assert rc == 0, out


def test_microservice_verify_fails_cross_import(tmp_path):
    tree = tmp_path / "out"
    od = tree / "order-svc/src/main/java/com/x/orders"
    bd = tree / "billing-svc/src/main/java/com/x/billing"
    od.mkdir(parents=True); bd.mkdir(parents=True)
    (tree / "order-svc/pom.xml").write_text("<project/>")
    (tree / "billing-svc/pom.xml").write_text("<project/>")
    (od / "OrderService.java").write_text(
        "package com.x.orders;\nimport com.x.billing.BillingClient;\n"
        "public class OrderService {}\n")
    (bd / "BillingClient.java").write_text("package com.x.billing;\npublic class BillingClient {}\n")
    rc, out = _run_verify("monolith-to-microservices", tree)
    assert rc != 0
    assert "cross-service in-process import" in out


def test_microservice_verify_fails_under_two_services(tmp_path):
    tree = tmp_path / "out"
    d = tree / "only-svc/src/main/java/com/x/only"
    d.mkdir(parents=True)
    (tree / "only-svc/pom.xml").write_text("<project/>")
    (d / "App.java").write_text("package com.x.only;\npublic class App {}\n")
    rc, out = _run_verify("monolith-to-microservices", tree)
    assert rc != 0
    assert "fewer than 2 services" in out


def test_microservice_verify_allows_shared_lib_import(tmp_path):
    """Importing a shared/common library (not a service) must NOT trip the gate."""
    tree = tmp_path / "out"
    od = tree / "order-svc/src/main/java/com/x/orders"
    bd = tree / "billing-svc/src/main/java/com/x/billing"
    cd = tree / "common-lib/src/main/java/com/x/common"
    od.mkdir(parents=True); bd.mkdir(parents=True); cd.mkdir(parents=True)
    (tree / "order-svc/pom.xml").write_text("<project/>")
    (tree / "billing-svc/pom.xml").write_text("<project/>")  # need >=2 services
    (tree / "common-lib/pom.xml").write_text("<project/>")
    (od / "OrderService.java").write_text(
        "package com.x.orders;\nimport com.x.common.Money;\npublic class OrderService {}\n")
    (bd / "B.java").write_text("package com.x.billing;\npublic class B {}\n")
    (cd / "Money.java").write_text("package com.x.common;\npublic class Money {}\n")
    rc, out = _run_verify("monolith-to-microservices", tree)
    assert rc == 0, out


# cross-service in-process import detection covers every supported language
# (java+python already covered above); each case builds two services where
# order-svc reaches into billing-svc's namespace/package/module in-process.

@pytest.mark.parametrize("lang,files", [
    ("go", {
        "order-svc/go.mod": "module acme/order\n",
        "order-svc/o.go": "package o\nimport \"acme/billing\"\n",
        "billing-svc/go.mod": "module acme/billing\n",
        "billing-svc/b.go": "package b\n",
    }),
    ("cs", {
        "order-svc/order.csproj": "<Project/>",
        "order-svc/O.cs": "using Acme.Billing;\nclass O {}\n",
        "billing-svc/billing.csproj": "<Project/>",
        "billing-svc/B.cs": "namespace Acme.Billing { class B {} }\n",
    }),
    ("php", {
        "order-svc/composer.json": "{}",
        "order-svc/o.php": "<?php namespace Acme\\Orders; use Acme\\Billing\\B; class O{} ?>\n",
        "billing-svc/composer.json": "{}",
        "billing-svc/b.php": "<?php namespace Acme\\Billing; class B{} ?>\n",
    }),
    ("js", {
        "order-svc/package.json": '{"name":"order-svc"}',
        "order-svc/o.js": "const b = require('billing-svc');\n",
        "billing-svc/package.json": '{"name":"billing-svc"}',
    }),
    ("rb", {
        "order-svc/Gemfile": "source 'https://rubygems.org'\n",
        "order-svc/o.rb": "require_relative '../billing-svc/b'\n",
        "billing-svc/Gemfile": "source 'https://rubygems.org'\n",
        "billing-svc/b.rb": "x = 1\n",
    }),
    ("cpp", {
        "order-svc/CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\n",
        "order-svc/o.cpp": '#include "../billing-svc/x.h"\n',
        "billing-svc/CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\n",
        "billing-svc/x.h": "#pragma once\n",
    }),
])
def test_microservice_verify_fails_cross_import_per_language(tmp_path, lang, files):
    tree = tmp_path / "out"
    for rel, content in files.items():
        p = tree / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    rc, out = _run_verify("monolith-to-microservices", tree)
    assert rc != 0, (lang, out)
    assert "cross-service in-process import" in out
    # the hit is labeled with the language: "  order-svc -> billing-svc: <lang> ..."
    assert f": {lang} " in out, (lang, out)


@pytest.mark.parametrize("lang,files", [
    ("go", {
        "order-svc/go.mod": "module acme/order\n",
        "order-svc/o.go": "package o\nimport \"net/http\"\n",
        "billing-svc/go.mod": "module acme/billing\n",
        "billing-svc/b.go": "package b\n",
    }),
    ("cs", {
        "order-svc/order.csproj": "<Project/>",
        "order-svc/O.cs": "using System.Net.Http;\nclass O {}\n",
        "billing-svc/billing.csproj": "<Project/>",
        "billing-svc/B.cs": "namespace Acme.Billing { class B {} }\n",
    }),
    ("php", {
        "order-svc/composer.json": "{}",
        "order-svc/o.php": "<?php namespace Acme\\Orders; $c = curl_init(); class O{} ?>\n",
        "billing-svc/composer.json": "{}",
        "billing-svc/b.php": "<?php namespace Acme\\Billing; class B{} ?>\n",
    }),
    ("js", {
        "order-svc/package.json": '{"name":"order-svc"}',
        "order-svc/o.js": "const http = require('http');\n",
        "billing-svc/package.json": '{"name":"billing-svc"}',
    }),
    ("rb", {
        "order-svc/Gemfile": "source 'https://rubygems.org'\n",
        "order-svc/o.rb": "require 'net/http'\n",
        "billing-svc/Gemfile": "source 'https://rubygems.org'\n",
        "billing-svc/b.rb": "x = 1\n",
    }),
    ("cpp", {
        "order-svc/CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\n",
        "order-svc/o.cpp": '#include <vector>\n',
        "billing-svc/CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\n",
        "billing-svc/x.h": "#pragma once\n",
    }),
])
def test_microservice_verify_passes_no_cross_import_per_language(tmp_path, lang, files):
    """Two services that talk over HTTP/stdlib (no in-process cross import) pass."""
    tree = tmp_path / "out"
    for rel, content in files.items():
        p = tree / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    rc, out = _run_verify("monolith-to-microservices", tree)
    assert rc == 0, (lang, out)