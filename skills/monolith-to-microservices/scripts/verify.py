#!/usr/bin/env python3
"""Verify decomposed output for monolith-to-microservices.

Stdlib-only structural gate:
  1. detect each service as a subdirectory (depth <= 3) that contains a build
     manifest and whose name is not a shared-like name (common/shared/lib/proto/...);
  2. assert >= 2 services (else: no decomposition happened -> FAIL);
  3. HARD GATE: no in-process import across a declared service boundary:
     - Java: service A's .java files `import <other-service-package>.<Class>` ;
     - Python: service A's .py files `import <other-service-module>` /
       `from <other-service-module> ...`;
  4. (warnings only, never fail) a service lacking a contract / entrypoint.

Shared-like dirs (common/shared/lib/util/proto/contracts/...) are NOT services;
imports into them are allowed (that is the shared library).
Exit non-zero on a cross-service in-process import or on <2 services.
"""
import os, sys, re

SKIP = (".tmb/backup", "/.git/", "__pycache__", "/node_modules/", "/dist/",
         "/build/", "/target/", "/.venv/", "/venv/")
MANIFEST_NAMES = {"pom.xml", "build.gradle", "build.gradle.kts", "package.json",
                  "go.mod", "requirements.txt", "pyproject.toml", "setup.py",
                  "cmakelists.txt", "meson.build", "composer.json", "gemfile"}
MANIFEST_SUFFIXES = (".csproj", ".fsproj", ".vbproj")
SHARED_NAMES = {"common", "commons", "shared", "share", "lib", "libs",
                "util", "utils", "proto", "protos", "contracts", "contract",
                "api", "config", "configs", "docs", "doc", "scripts", "script",
                "test", "tests", "spec", "specs", "resources", "assets",
                "schemas", "schema", "model", "models", "types", "dto", "dtos"}
# dirs treated as a parent of services (not a service itself)
PARENT_NAMES = {"services", "apps", "application", "applications", "modules", "backends"}

JAVA_PACKAGE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.M)
JAVA_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)\s*;", re.M)
PY_IMPORT = re.compile(r"^\s*import\s+([\w.]+)", re.M)
PY_FROM = re.compile(r"^\s*from\s+([\w.]+)\s+import", re.M)
PY_LOCAL_DEF = re.compile(r"^\s*(?:def|class)\s+(\w+)")


def _skipped(p):
    return any(s in p for s in SKIP)


def _is_shared_name(name):
    """A shared/library dir name: exact match, or the first token before -/_
    is a shared word (common-lib, shared-util, lib-core, proto-api)."""
    low = name.lower()
    if low in SHARED_NAMES:
        return True
    token = re.split(r"[-_]", low, 1)[0]
    return token in SHARED_NAMES


def _has_manifest(d):
    for f in os.listdir(d):
        low = f.lower()
        if low in MANIFEST_NAMES or low.endswith(MANIFEST_SUFFIXES):
            return True
    return False


def _collect_services(root):
    """Return list of (abs_dir, rel_name) service dirs."""
    services = []
    for dp, dn, fn in os.walk(root):
        if _skipped(dp + "/"):
            continue
        rel = os.path.relpath(dp, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth == 0 or depth > 3:
            continue
        name = os.path.basename(dp)
        if _is_shared_name(name) or name.lower() in PARENT_NAMES:
            continue
        if _has_manifest(dp):
            services.append((dp, name, rel))
    # de-duplicate nested (a service dir's subdirs rarely have manifests, but
    # if a service contains a nested module with its own manifest, prefer the
    # shallowest): keep a dir only if no ancestor already in the set
    services.sort(key=lambda t: t[2].count(os.sep))
    kept = []
    prefixes = []
    for dp, name, rel in services:
        if any(rel == p or rel.startswith(p + os.sep) for p in prefixes):
            continue
        kept.append((dp, name, rel))
        prefixes.append(rel)
    return kept


def _java_package_roots(service_dir):
    """Top-level java packages declared in this service's .java files."""
    roots = set()
    for dp, dn, fn in os.walk(service_dir):
        if _skipped(dp + "/"):
            continue
        for f in fn:
            if not f.endswith(".java"):
                continue
            try:
                txt = open(os.path.join(dp, f), encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            for m in JAVA_PACKAGE.finditer(txt):
                roots.add(m.group(1))
    return roots


def _java_imports(service_dir):
    """All java import targets in this service's .java files."""
    imps = set()
    for dp, dn, fn in os.walk(service_dir):
        if _skipped(dp + "/"):
            continue
        for f in fn:
            if not f.endswith(".java"):
                continue
            try:
                txt = open(os.path.join(dp, f), encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            for m in JAVA_IMPORT.finditer(txt):
                imps.add(m.group(1))
    return imps


def _py_imports(service_dir):
    """Top-level module names imported by this service's .py files."""
    imps = set()
    for dp, dn, fn in os.walk(service_dir):
        if _skipped(dp + "/"):
            continue
        for f in fn:
            if not f.endswith(".py"):
                continue
            try:
                txt = open(os.path.join(dp, f), encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            for m in PY_IMPORT.finditer(txt):
                imps.add(m.group(1).split(".")[0])
            for m in PY_FROM.finditer(txt):
                imps.add(m.group(1).split(".")[0])
    # a service's own modules aren't cross-imports; drop the service's own dir name
    return imps


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    root = os.path.abspath(root)
    fails = []
    warns = []

    services = _collect_services(root)
    print(f"[services] {len(services)} service(s): {[s[1] for s in services]}")
    if len(services) < 2:
        fails.append("fewer than 2 services found — no decomposition happened "
                     "(need >=2 subdirectories each with its own build manifest, "
                     "excluding shared/common/lib/proto/contracts)")

    # build package/module ownership per service
    java_roots = {}   # service name -> set of java package roots
    py_modules = {}   # service name -> its own dir name (importable)
    java_imports = {}  # service name -> set of import targets
    py_imports = {}    # service name -> set of imported top-level modules
    for dp, name, rel in services:
        java_roots[name] = _java_package_roots(dp)
        java_imports[name] = _java_imports(dp)
        py_imports[name] = _py_imports(dp)
        py_modules[name] = name.replace("-", "_").replace(".", "_")

    # HARD GATE: cross-service in-process imports
    cross_hits = []
    names = [s[1] for s in services]
    for a in names:
        # java: a's imports that fall under another service's package root
        for imp in java_imports.get(a, ()):
            for b in names:
                if b == a:
                    continue
                for root_pkg in java_roots.get(b, ()):
                    if imp == root_pkg or imp.startswith(root_pkg + "."):
                        cross_hits.append((a, b, "java import " + imp))
        # python: a imports another service's module name
        own_mod = py_modules.get(a)
        for imp in py_imports.get(a, ()):
            for b in names:
                if b == a:
                    continue
                if imp == py_modules.get(b) and imp != own_mod:
                    cross_hits.append((a, b, "python import " + imp))

    if cross_hits:
        fails.append("cross-service in-process import found (must call over HTTP/gRPC/CKafka):")
        for a, b, detail in cross_hits[:20]:
            fails.append(f"  {a} -> {b}: {detail}")
    else:
        print("[imports] no cross-service in-process imports (OK)")

    # warnings (non-fatal): services without a contract / entrypoint
    CONTRACT_EXT = (".yaml", ".yml", ".proto", ".json")
    for dp, name, rel in services:
        has_contract = False
        has_entry = False
        for d2, _, fns in os.walk(dp):
            for f in fns:
                low = f.lower()
                if low.endswith(".proto") or low.endswith((".openapi.yaml", ".openapi.yml")) \
                        or "openapi" in low or "contract" in low:
                    has_contract = True
                if low in ("main.java", "application.java", "app.py", "main.py",
                           "main.go", "server.js", "index.js", "program.cs",
                           "main.cpp", "index.ts", "server.ts"):
                    has_entry = True
        if not has_contract:
            warns.append(f"{name}: no contract file found (openapi/proto) — recommended")
        if not has_entry:
            warns.append(f"{name}: no obvious entrypoint (main/app/server) found — check manually")

    for w in warns:
        print("[warn]", w)

    print("verify:", "FAIL" if fails else "OK")
    if fails:
        for f in fails:
            print("  -", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())