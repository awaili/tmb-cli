#!/usr/bin/env python3
"""Verify decomposed output for monolith-to-microservices.

Stdlib-only structural gate:
  1. detect each service as a subdirectory (depth <= 3) that contains a build
     manifest and whose name is not a shared-like name (common/shared/lib/proto/...);
  2. assert >= 2 services (else: no decomposition happened -> FAIL);
  3. HARD GATE: no in-process import across a declared service boundary, for
     every language the skill supports:
     - Java:   `import <other-service-package>.<Class>` (prefix match on package roots)
     - Go:     `import "<other-service-module>/..."` (prefix match on go.mod module path)
     - C#:     `using <other-service-namespace>.X` (prefix match on declared namespaces / csproj)
     - Python: `import <other-service-module>` / `from <other-service-module> ...` (exact)
     - PHP:    `use <other-service-namespace>\X` (prefix match on declared namespaces);
               plus relative require/include into a sibling service dir
     - JS/TS:  `require("<other-service-pkg>")` / `import ... from "<pkg>"` (exact on
               package.json name / dir name); plus relative `../<sibling>/` imports
     - Ruby:   `require "<other-service-gem>"` (exact on gemspec name / dir name);
               plus `require_relative "../<sibling>/..."`
     - C++:    `#include "../<sibling>/..."` (relative sibling only; <angle> is system)
  4. (warnings only, never fail) a service lacking a contract / entrypoint.

Shared-like dirs (common/shared/lib/util/proto/contracts/...) are NOT services;
imports into them are allowed (that is the shared library).
Exit non-zero on a cross-service in-process import or on <2 services.
"""
import os, sys, re, json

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

LANGS = ("java", "go", "cs", "py", "php", "js", "rb", "cpp")

# --- language regexes ---
JAVA_PACKAGE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.M)
JAVA_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)\s*;", re.M)
GO_IMPORT = re.compile(r'^\s*(?:import\s+)?["]([^"]+)["]\s*(?://.*)?$', re.M)  # import "x" or block "x"
CS_NAMESPACE = re.compile(r"^\s*namespace\s+([\w.]+)\b", re.M)
CS_USING = re.compile(r"^\s*using\s+(?:static\s+)?([\w.]+)\s*;", re.M)
PY_IMPORT = re.compile(r"^\s*import\s+([\w.]+)", re.M)
PY_FROM = re.compile(r"^\s*from\s+([\w.]+)\s+import", re.M)
PHP_NAMESPACE = re.compile(r"\bnamespace\s+([\w\\]+)")
PHP_USE = re.compile(r"\buse\s+(?:function\s+|const\s+)?([\w\\]+)")
PHP_REQUIRE = re.compile(r"""^\s*(?:require|require_once|include|include_once)\s*\(?\s*['"]([^'"]+)['"]""")
JS_SPEC = re.compile(r"""(?:from\s+|import\s*\(?\s*|require(?:\.resolve)?\s*\(\s*)['"]([^'"]+)['"]""")
RB_REQUIRE = re.compile(r"""^\s*require(?:_relative)?\s+['"]([^'"]+)['"]""", re.M)
CPP_INCLUDE = re.compile(r'#\s*include\s*"([^"]+)"')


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


def _read(p):
    try:
        return open(p, encoding="utf-8", errors="ignore").read()
    except Exception:
        return ""


def _walk_files(service_dir, exts):
    for dp, dn, fn in os.walk(service_dir):
        if _skipped(dp + "/"):
            continue
        for f in fn:
            if f.lower().endswith(exts):
                yield os.path.join(dp, f)


def _relative_sibling(spec):
    """For a relative import path that escapes the current dir (starts with
    `../`), return the sibling directory name it points into; else None.
    `./x` is local (same service) and returns None; `../billing/x` -> billing."""
    spec = spec.replace("\\", "/")
    if not spec.startswith("../"):
        return None
    parts = [p for p in spec.split("/") if p]
    while parts and parts[0] == "..":
        parts.pop(0)
    return parts[0] if parts else None


# --- per-language (owned, bare_imports, relative_imports) extractors ---
# owned:        identifiers this service declares/owns (another service importing
#               one of these, matched per the language rule, is a cross-import)
# bare_imports: non-relative specifiers this service imports
# rel_imports:  sibling dir names this service imports via a relative `../` path

def _lang_java(service_dir):
    own, bare = set(), set()
    for p in _walk_files(service_dir, (".java",)):
        t = _read(p)
        for m in JAVA_PACKAGE.finditer(t):
            own.add(m.group(1))
        for m in JAVA_IMPORT.finditer(t):
            bare.add(m.group(1))
    return own, bare, set()


def _lang_go(service_dir):
    own, bare = set(), set()
    gm = os.path.join(service_dir, "go.mod")
    if os.path.isfile(gm):
        m = re.search(r"^\s*module\s+(\S+)", _read(gm), re.M)
        if m:
            own.add(m.group(1))
    for p in _walk_files(service_dir, (".go",)):
        for m in GO_IMPORT.finditer(_read(p)):
            bare.add(m.group(1))
    return own, bare, set()


def _lang_cs(service_dir):
    own, bare = set(), set()
    for f in os.listdir(service_dir):
        if f.lower().endswith(".csproj"):
            own.add(f.rsplit(".", 1)[0])  # RootNamespace defaults to the csproj name
    for p in _walk_files(service_dir, (".cs",)):
        t = _read(p)
        for m in CS_NAMESPACE.finditer(t):
            own.add(m.group(1))
        for m in CS_USING.finditer(t):
            bare.add(m.group(1))
    return own, bare, set()


def _lang_py(service_dir, name):
    own = {name.replace("-", "_").replace(".", "_")}  # importable module name
    bare = set()
    for p in _walk_files(service_dir, (".py",)):
        t = _read(p)
        for m in PY_IMPORT.finditer(t):
            bare.add(m.group(1).split(".")[0])
        for m in PY_FROM.finditer(t):
            bare.add(m.group(1).split(".")[0])
    return own, bare, set()


def _lang_php(service_dir):
    own, bare, rel = set(), set(), set()
    for p in _walk_files(service_dir, (".php",)):
        t = _read(p)
        for m in PHP_NAMESPACE.finditer(t):
            own.add(m.group(1))
        for m in PHP_USE.finditer(t):
            bare.add(m.group(1))
        for m in PHP_REQUIRE.finditer(t):
            sib = _relative_sibling(m.group(1))
            if sib:
                rel.add(sib)
    return own, bare, rel


def _lang_js(service_dir, name):
    own = {name}  # dir name; bare require/import may use it
    pj = os.path.join(service_dir, "package.json")
    if os.path.isfile(pj):
        try:
            j = json.loads(_read(pj))
            if isinstance(j, dict) and j.get("name"):
                own.add(j["name"])
        except Exception:
            pass
    bare, rel = set(), set()
    for p in _walk_files(service_dir, (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")):
        for m in JS_SPEC.finditer(_read(p)):
            spec = m.group(1)
            if spec.startswith("."):
                sib = _relative_sibling(spec)
                if sib:
                    rel.add(sib)
            else:
                bare.add(spec)
    return own, bare, rel


def _lang_rb(service_dir, name):
    own = {name}  # dir name
    for f in os.listdir(service_dir):
        if f.lower().endswith(".gemspec"):
            m = re.search(r"\.name\s*=\s*['\"]([^'\"]+)['\"]", _read(os.path.join(service_dir, f)))
            if m:
                own.add(m.group(1))
    bare, rel = set(), set()
    for p in _walk_files(service_dir, (".rb",)):
        for m in RB_REQUIRE.finditer(_read(p)):
            spec = m.group(1)
            if spec.startswith("."):
                sib = _relative_sibling(spec)
                if sib:
                    rel.add(sib)
            else:
                bare.add(spec)
    return own, bare, rel


def _lang_cpp(service_dir):
    rel = set()
    for p in _walk_files(service_dir, (".cpp", ".cc", ".cxx", ".c", ".hpp", ".hh", ".hxx", ".h")):
        for m in CPP_INCLUDE.finditer(_read(p)):
            sib = _relative_sibling(m.group(1))
            if sib:
                rel.add(sib)
    return set(), set(), rel


def _match(lang, imp, owned):
    """Does import `imp` fall under `owned` (i.e. belong to the owning service)?"""
    if not owned:
        return False
    if lang in ("java", "cs"):
        return imp == owned or imp.startswith(owned + ".")
    if lang == "go":
        return imp == owned or imp.startswith(owned + "/")
    if lang == "php":
        return imp == owned or imp.startswith(owned + "\\")
    # py, js, rb: bare specifier exact match
    return imp == owned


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

    # per service, per language: (owned, bare_imports, relative_imports)
    per_lang = {}
    for dp, name, rel in services:
        per_lang[name] = {
            "java": _lang_java(dp),
            "go": _lang_go(dp),
            "cs": _lang_cs(dp),
            "py": _lang_py(dp, name),
            "php": _lang_php(dp),
            "js": _lang_js(dp, name),
            "rb": _lang_rb(dp, name),
            "cpp": _lang_cpp(dp),
        }
    names = [s[1] for s in services]

    # HARD GATE: cross-service in-process imports (all languages)
    cross_hits = []
    for a in names:
        for lang in LANGS:
            _oa, bare, rel = per_lang[a][lang]
            for b in names:
                if b == a:
                    continue
                ob, _, _ = per_lang[b][lang]
                # bare imports matched against b's owned identifiers
                for imp in bare:
                    for o in ob:
                        if _match(lang, imp, o):
                            cross_hits.append((a, b, f"{lang} {imp}"))
                # relative imports pointing into b's directory
                for sib in rel:
                    if sib == b:
                        cross_hits.append((a, b, f"{lang} relative ../{sib}/"))

    if cross_hits:
        fails.append("cross-service in-process import found (must call over HTTP/gRPC/CKafka):")
        for a, b, detail in cross_hits[:20]:
            fails.append(f"  {a} -> {b}: {detail}")
    else:
        print("[imports] no cross-service in-process imports (OK)")

    # warnings (non-fatal): services without a contract / entrypoint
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