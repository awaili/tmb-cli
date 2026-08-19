"""Transform phase: apply plan.json -> mirror tree -> per-file LLM rewrite -> heal -> residual gate.

Default writes to an out mirror dir; --apply copies changed files back to source (after backup).
"""
import os, json, subprocess, shutil, shlex, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import prompts, skills as sk_mod, llm, fsutil

LANG_BY_FILE = {
    "pom.xml": "java", "build.gradle": "java", "build.gradle.kts": "java",
    "requirements.txt": "python", "pyproject.toml": "python", "setup.py": "python",
    "cmakelists.txt": "cpp", "meson.build": "cpp", "conanfile.txt": "cpp",
    "go.mod": "go",
    "package.json": "javascript", "package-lock.json": "javascript",
    "composer.json": "php", "gemfile": "ruby", "gemfile.lock": "ruby",
    "packages.config": "csharp",
}
CFG_SUFFIX = (".yml", ".yaml", ".properties", ".env", ".conf", ".ini", ".toml")


def _lang_for(path):
    name = os.path.basename(path).lower()
    if name in LANG_BY_FILE:
        return LANG_BY_FILE[name]
    if name.endswith(".sql") or name.endswith((".pks", ".pkb", ".trg", ".vw", ".func")):
        return "sql"
    if name.endswith(".py"):
        return "python"
    if name.endswith((".java", ".kt", ".kts", ".scala", ".sc")):
        return "java"
    if name.endswith((".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")):
        return "javascript"
    if name.endswith((".cs", ".csx", ".csproj", ".fsproj", ".vbproj", ".props", ".targets")):
        return "csharp"
    if name.endswith(".php"):
        return "php"
    if name.endswith(".rb"):
        return "ruby"
    if name.endswith(".go"):
        return "go"
    if name.endswith((".cpp", ".cc", ".cxx", ".h", ".hpp")):
        return "cpp"
    if name.endswith(CFG_SUFFIX) or name in (".env",):
        return "config"
    return "config"


def _global_conventions(plan, skill):
    bc = plan.get("build_changes", [])
    lines = [f"Target: {skill['fm'].get('target','')}.",
             "Apply dependency/driver/connection switches listed in build_changes.",
             "Region: ap-* (e.g. ap-guangzhou). Credentials: SecretId/SecretKey "
             "(env TENCENTCLOUD_SECRET_ID / TENCENTCLOUD_SECRET_KEY)."]
    if skill["id"] == "onprem-to-tencent":
        lines.append(
            "Never keep self-hosted endpoints (localhost / 127.0.0.1 / 10.* / 192.168.* / "
            "172.16-31.*) as code defaults, env fallbacks, or comments — the verify gate fails "
            "on any literal self-hosted endpoint. Use an explicit placeholder (e.g. "
            "<tencentdb-host>) or require the env var (os.environ[...]).")
    if skill["id"] == "containerize-tencent":
        lines.append(
            "Container images MUST be published to Tencent TCR "
            "(ccr.ccs.tencentyun.com/<ns>/<repo>:<tag> or a region TCR endpoint). "
            "Credentials (SecretId/SecretKey, DB passwords, API keys) MUST be injected via "
            "K8s Secret + env (valueFrom.secretKeyRef) or runtime env, NEVER hardcoded in a "
            "Dockerfile or manifest — the verify gate fails on any literal secret. Add "
            "livenessProbe/readinessProbe on the framework's health endpoint "
            "(Spring Boot /actuator/health, FastAPI /health, Express /healthz, Go /healthz). "
            "Externalize config to env (12-factor): server.port -> ${PORT:8080}, DB url -> ${DB_URL}.")
    if skill["id"] == "monolith-to-microservices":
        lines.append(
            "Each declared service MUST be self-contained: own build file, own entrypoint, "
            "own config. Services communicate over HTTP/gRPC (sync) or CKafka/CMQ (async), "
            "NEVER via in-process imports across service boundaries — the verify gate fails "
            "on any cross-service in-process import. Give each service its own DB/schema; a "
            "shared mutable DB across services is a red flag (mark tmb-uncertain + preserve). "
            "Put shared code in a common/shared library module, not a service.")
    for b in bc:
        lines.append(f"- {b.get('file','')}: {b.get('change','')}")
    return "\n".join(lines)


def _read(rel, root):
    p = Path(root) / rel
    if not p.exists():
        return None
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return None


def _transform_file(rel, language, obj_type, level, change_spec, plan, skill,
                    src_root, out_root, *, model=None):
    """Transform one file. Returns (out_text, usage) or (None, None) if unreadable/blue."""
    src_text = _read(rel, src_root)
    if src_text is None:
        return None, None
    if level == "blue":
        # already mirrored verbatim; nothing to do
        return src_text, None
    guide = sk_mod.domain_guide_text(skill, language=language)
    tmpl = prompts.load_prompt("04-transform.md")
    user = prompts.fill(tmpl,
        DOMAIN_GUIDE=guide,
        TARGET=skill["fm"].get("target", ""),
        FILE_PATH=rel, LANGUAGE=language, OBJ_TYPE=obj_type or "file",
        LEVEL=level, CHANGE_SPEC=change_spec,
        GLOBAL_CONVENTIONS=_global_conventions(plan, skill),
        FILE_CONTENT=src_text,
    )
    content, usage = llm.ask(prompts.system_prompt(), user, model=model, temperature=0.1)
    content = prompts.strip_fences(content)
    if not content.endswith("\n") and src_text.endswith("\n"):
        content += "\n"
    return content, usage


def _create_file(rel, language, kind, change_spec, plan, skill, src_root, out_root,
                 *, model=None):
    """Generate a net-new file that does not exist in source (Dockerfile, compose,
    k8s manifest, extracted service module, contract, shared lib, configmap).
    Uses 04b-create.md (no FILE_CONTENT). If the file happens to already exist in
    source, callers should use _transform_file instead."""
    guide = sk_mod.domain_guide_text(skill, language=language)
    tmpl = prompts.load_prompt("04b-create.md")
    user = prompts.fill(tmpl,
        DOMAIN_GUIDE=guide,
        TARGET=skill["fm"].get("target", ""),
        FILE_PATH=rel, LANGUAGE=language, KIND=kind,
        CHANGE_SPEC=change_spec,
        GLOBAL_CONVENTIONS=_global_conventions(plan, skill),
    )
    content, usage = llm.ask(prompts.system_prompt(), user, model=model, temperature=0.1)
    content = prompts.strip_fences(content)
    if content and not content.endswith("\n"):
        content += "\n"
    return content, usage


def run(path, skill, out_dir, plan, *, apply=False, heal_rounds=0,
        build_cmd=None, test_cmd=None, model=None, verbose=False,
        agent=False, max_steps=24, jobs=1, mem_threshold=32000, mem_keep=6000):
    src_root = Path(path).resolve()
    out_root = Path(out_dir) / "out"
    out_root.mkdir(parents=True, exist_ok=True)

    # 1. mirror source tree -> out (so out is a complete result tree)
    if verbose:
        print("[transform] mirroring source tree -> out/")
    fsutil.mirror_tree(src_root, out_root)

    changes = []  # {path, language, level, +lines, -lines, healed, heal_rounds}
    total_usage = {"in": 0, "out": 0}
    transformed_files = []  # rel paths that were LLM-rewritten (heal candidates)

    def _acc(usage):
        if usage:
            total_usage["in"] += usage.get("prompt_tokens", 0) or 0
            total_usage["out"] += usage.get("completion_tokens", 0) or 0

    # 2-3. build_changes + items, parallelized across `jobs` workers.
    # Each unit is an independent LLM call (or a blue no-op); writes go to
    # distinct paths, so they are safe to run concurrently.
    units = []
    for b in plan.get("build_changes", []):
        rel = b.get("file", "")
        if rel:
            units.append({"kind": "build", "rel": rel, "lang": _lang_for(rel),
                          "obj": "build", "level": "green", "change": b.get("change", "")})
    for it in plan.get("items", []):
        rel = it.get("path", "")
        if not rel:
            continue
        units.append({"kind": "item", "rel": rel,
                      "lang": it.get("language") or _lang_for(rel),
                      "obj": it.get("obj_type", "file"),
                      "level": it.get("level", "green"), "change": it.get("change", "")})
    for c in plan.get("creates", []):
        rel = c.get("path", "")
        if not rel:
            continue
        units.append({"kind": "create", "rel": rel,
                      "lang": c.get("language") or _lang_for(rel),
                      "obj": c.get("kind", "create"),
                      "level": "green", "change": c.get("change", "")})

    lock = threading.Lock()

    def handle(unit):
        rel, lang, level = unit["rel"], unit["lang"], unit["level"]
        if unit["kind"] == "create":
            if verbose:
                print(f"[transform] create: {rel} ({lang}/{unit['obj']})")
            # if the file already exists in source, refine it in place; else generate new
            if (src_root / rel).exists():
                out_text, usage = _transform_file(rel, lang, unit["obj"], "green",
                                                  unit["change"], plan, skill,
                                                  src_root, out_root, model=model)
            else:
                out_text, usage = _create_file(rel, lang, unit["obj"], unit["change"],
                                               plan, skill, src_root, out_root, model=model)
            if out_text is None:
                return
            with lock:
                _acc(usage)
                (out_root / rel).parent.mkdir(parents=True, exist_ok=True)
                (out_root / rel).write_text(out_text)
                transformed_files.append(rel)
                old = _read(rel, src_root) or ""
                a, r = fsutil.diffstat(old, out_text)
                changes.append({"path": rel, "language": lang, "level": "green",
                                "plus": a, "minus": r, "healed": False, "heal_rounds": 0})
            return
        if level == "blue":
            with lock:
                changes.append({"path": rel, "language": lang, "level": "blue",
                                "plus": 0, "minus": 0, "healed": False, "heal_rounds": 0})
            if verbose:
                print(f"[transform] blue (verbatim): {rel}")
            return
        if verbose:
            print(f"[transform] {level}: {rel} ({lang})")
        out_text, usage = _transform_file(rel, lang, unit["obj"], level, unit["change"],
                                          plan, skill, src_root, out_root, model=model)
        if out_text is None:
            return
        with lock:
            _acc(usage)
            (out_root / rel).parent.mkdir(parents=True, exist_ok=True)
            (out_root / rel).write_text(out_text)
            if level == "green" or unit["kind"] == "build":
                transformed_files.append(rel)
            old = _read(rel, src_root) or ""
            a, r = fsutil.diffstat(old, out_text)
            changes.append({"path": rel, "language": lang, "level": level,
                            "plus": a, "minus": r, "healed": False, "heal_rounds": 0})

    if jobs and jobs > 1 and len(units) > 1:
        with ThreadPoolExecutor(max_workers=jobs) as ex:
            list(ex.map(handle, units))
    else:
        for u in units:
            handle(u)

    # 3b. mark red-risk files with tmb-uncertain (robust regardless of whether the
    # plan placed them as red items, blue items, or only in risks[]). Preserves the
    # file verbatim and prepends a tmb-uncertain comment summarizing the red risks.
    risk_marked = _mark_risks_in_out(plan, out_root)
    for rm in risk_marked:
        with lock:
            changes.append({"path": rm["path"], "language": rm["language"], "level": "red",
                            "plus": rm["plus"], "minus": 0, "healed": False, "heal_rounds": 0,
                            "note": "red risk preserved + tmb-uncertain"})

    # 4. heal loop (narrow) OR agentic fixup
    heal_log = []
    agent_state = None
    if agent:
        agent_state = _agent_fixup(skill, plan, out_dir, out_root, src_root,
                                   model=model, max_steps=max_steps,
                                   build_cmd=build_cmd, test_cmd=test_cmd,
                                   verbose=verbose,
                                   mem_threshold=mem_threshold, mem_keep=mem_keep)
        heal_log = agent_state.get("log", [])
    else:
        rounds = heal_rounds or plan.get("heal", {}).get("rounds", 0) or 0
        build = build_cmd or plan.get("heal", {}).get("build")
        test = test_cmd or plan.get("heal", {}).get("test")
        if (build or test) and rounds > 0 and transformed_files:
            heal_log = _heal_loop(skill, plan, src_root, out_root, transformed_files,
                                  build, test, rounds, model=model, verbose=verbose)
            # mark healed files in changes
            healed_set = {h["path"] for h in heal_log if h.get("path")}
            for c in changes:
                if c["path"] in healed_set:
                    c["healed"] = True
                    c["heal_rounds"] = max((h["round"] for h in heal_log if h.get("path") == c["path"]), default=0)

    # 5. residual-SDK / verification gate (run skill's verify.py)
    verify_result = _run_verify(skill, out_root, verbose=verbose)

    # 6. write state
    state = {
        "src_root": str(src_root),
        "out_root": str(out_root),
        "changes": changes,
        "transformed_files": transformed_files,
        "heal_log": heal_log,
        "agent": agent_state,
        "verify": verify_result,
        "usage": total_usage,
        "applied": False,
    }
    (Path(out_dir) / "transform.json").write_text(json.dumps(state, indent=2, ensure_ascii=False))

    # 7. apply to source if requested
    if apply:
        bdir = fsutil.backup_source(src_root)
        state["backup"] = str(bdir)
        fsutil.apply_to_source(out_root, src_root, [c["path"] for c in changes if c["level"] != "blue" or c["plus"] or c["minus"]])
        state["applied"] = True
        (Path(out_dir) / "transform.json").write_text(json.dumps(state, indent=2, ensure_ascii=False))
        if verbose:
            print(f"[transform] applied to source (backup: {bdir})")

    if verbose:
        b = sum(1 for c in changes if c["level"] == "blue")
        g = sum(1 for c in changes if c["level"] == "green")
        print(f"[transform] done: {len(changes)} files (blue={b} green={g}); "
              f"verify={'PASS' if verify_result['ok'] else 'FAIL'}")
    return state


def _heal_loop(skill, plan, src_root, out_root, transformed_files, build, test, rounds,
               *, model=None, verbose=False):
    log = []
    guide_cache = {}
    for rnd in range(1, rounds + 1):
        cmd = test or build
        if not cmd:
            break
        if verbose:
            print(f"[heal] round {rnd}/{rounds}: running {cmd}")
        rc, out = _run_shell(cmd, cwd=str(out_root))
        if rc == 0:
            if verbose:
                print(f"[heal] round {rnd}: build/test passed; stopping")
            log.append({"round": rnd, "passed": True})
            break
        if verbose:
            print(f"[heal] round {rnd}: failed (rc={rc}); feeding errors back")
        log.append({"round": rnd, "passed": False, "errors": out[-3000:]})
        err = out[-3000:]
        # try to heal each transformed file whose path appears in the error log
        touched = False
        for rel in transformed_files:
            if rel in err or os.path.basename(rel) in err:
                lang = _lang_for(rel)
                cur = _read(rel, out_root)
                if cur is None:
                    continue
                guide = sk_mod.domain_guide_text(skill, language=lang)
                tmpl = prompts.load_prompt("05-heal.md")
                spec = _spec_for(plan, rel)
                user = prompts.fill(tmpl,
                    DOMAIN_GUIDE=guide, TARGET=skill["fm"].get("target", ""),
                    FILE_PATH=rel, LANGUAGE=lang, CHANGE_SPEC=spec,
                    CURRENT_CONTENT=cur, ERROR_LOG=err, ATTEMPT=f"{rnd}/{rounds}")
                fixed, usage = llm.ask(prompts.system_prompt(), user, model=model, temperature=0.1)
                fixed = prompts.strip_fences(fixed)
                if fixed and fixed != cur:
                    (out_root / rel).write_text(fixed)
                    log.append({"round": rnd, "path": rel, "fixed": True})
                    touched = True
        if not touched:
            if verbose:
                print(f"[heal] round {rnd}: no file matched in errors; stopping")
            # still log the failure for the report
            log.append({"round": rnd, "path": None, "fixed": False,
                        "note": "no transformed file matched in error log"})
            break
    return log


def _spec_for(plan, rel):
    for b in plan.get("build_changes", []):
        if b.get("file") == rel:
            return b.get("change", "")
    for it in plan.get("items", []):
        if it.get("path") == rel:
            return it.get("change", "")
    return ""


def _run_shell(cmd, cwd=None):
    try:
        r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True,
                           timeout=600)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return 1, f"[tmb] command failed to run: {e}"


def _run_verify(skill, out_root, *, verbose=False):
    vscript = skill["dir"] / "scripts" / "verify.py"
    if not vscript.exists():
        return {"ok": True, "output": "(no verify.py for skill)", "skipped": True}
    try:
        r = subprocess.run(["python3", str(vscript), str(out_root)],
                           capture_output=True, text=True, timeout=300)
        out = (r.stdout or "") + (r.stderr or "")
        if verbose:
            print(f"[verify] rc={r.returncode}\n{out[-800:]}")
        return {"ok": r.returncode == 0, "output": out, "skipped": False}
    except Exception as e:
        return {"ok": False, "output": f"verify.py failed to run: {e}", "skipped": False}


def _mark_risks_in_out(plan, out_root):
    """For files referenced in plan risks[] that don't already contain a tmb-uncertain
    marker, prepend a tmb-uncertain comment summarizing the red risks. Preserves the
    file body verbatim. Returns [{path, language, plus}] for each file marked."""
    import re as _re
    out_root = Path(out_root)
    comment_prefix = {
        ".sql": "-- ", ".pks": "-- ", ".pkb": "-- ", ".trg": "-- ", ".vw": "-- ", ".func": "-- ",
        ".py": "# ", ".yml": "# ", ".yaml": "# ", ".properties": "# ", ".env": "# ", ".sh": "# ",
        ".java": "// ", ".kt": "// ", ".cpp": "// ", ".cc": "// ", ".cxx": "// ", ".h": "// ", ".hpp": "// ",
    }
    # collect risk points per file
    file_risks = {}
    rx = _re.compile(r"([\w./-]+\.(?:sql|pks|pkb|trg|vw|func|java|kt|py|cpp|cc|cxx|hpp|h|yml|yaml|properties|env|xml))")
    for r in plan.get("risks", []):
        point = r.get("point", "") + " " + r.get("min_human_step", "")
        for m in rx.findall(point):
            file_risks.setdefault(m, []).append(r.get("point", "")[:160])
    marked = []
    for rel, points in file_risks.items():
        p = out_root / rel
        if not p.exists():
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if "tmb-uncertain" in txt:
            continue
        ext = p.suffix.lower()
        if ext == ".xml":
            block = "<!-- tmb-uncertain (red risks, preserve verbatim):\n" + \
                    "\n".join(f"  - {pt}" for pt in points[:4]) + "\n-->\n"
        else:
            pref = comment_prefix.get(ext, "# ")
            block = pref + "tmb-uncertain (red risks, preserve verbatim):\n" + \
                    "".join(pref + "  - " + pt + "\n" for pt in points[:4])
        p.write_text(block + txt, encoding="utf-8")
        lang = _lang_for(rel)
        marked.append({"path": rel, "language": lang, "plus": block.count("\n")})
    return marked


_AGENT_ADDENDUM = """

You are now driving an agentic fix loop with tools. You have: read_file, write_file,
list_dir, grep, run_build, run_verify, read_plan. The migrated tree is in out/.
Drive observe -> act -> observe until goals pass, then stop (reply with text, no tool call).
"""


def _agent_fixup(skill, plan, out_dir, out_root, src_root, *,
                 model=None, max_steps=24, build_cmd=None, test_cmd=None, verbose=False,
                 mem_threshold=32000, mem_keep=6000):
    """Run the tool-use agent to make build + verify pass. Returns state dict."""
    from .tools import Tools
    from .agent import Agent
    from .prompts import system_prompt
    out_dir = Path(out_dir)
    tools = Tools(out_root, src_root, plan, skill, verbose=verbose,
                  can_spawn=True, model=model, max_steps=max_steps)
    transcript = out_dir / "agent_transcript.json"
    agent = Agent(tools, model=model, max_steps=max_steps,
                  verbose=verbose, transcript_path=transcript,
                  mem_threshold=mem_threshold, mem_keep=mem_keep)

    build = build_cmd or plan.get("heal", {}).get("build", "")
    test = test_cmd or plan.get("heal", {}).get("test", "")
    target = skill["fm"].get("target", "")
    cmds = []
    if test:
        cmds.append(f"test: `{test}`")
    if build:
        cmds.append(f"build: `{build}`")
    cmds_txt = "; ".join(cmds) or "(no build/test command configured — focus on run_verify)"
    goal = (
        f"The fixed pipeline already applied plan.json to the out/ tree. Your job: make it "
        f"actually build and verify. Skill: {skill['id']} (target: {target}).\n\n"
        f"Loop until both pass, then STOP (no tool call, reply with a short summary):\n"
        f"1. Call run_verify. For code skills it must return ok=true (zero residual source-SDK). "
        f"For SQL skills ok=true (lint/parse clean).\n"
        f"2. If a build/test command is available, run it via run_build and make it pass. "
        f"Available commands: {cmds_txt}. Run test first if present, else build.\n"
        f"3. Use read_file/grep to inspect failures; use write_file to fix. Only fix what is broken.\n"
        f"4. NEVER revert Tencent Cloud targets back to source: do not turn COSClient back into "
        f"boto3/Azure/GCP/Alibaba SDK, COALESCE back into NVL, jakarta back into javax, psycopg2 "
        f"back into oracledb. Find the correct fix under the Tencent target.\n"
        f"5. For anything you cannot safely fix (no Tencent equivalent, semantic uncertainty), "
        f"add a tmb-uncertain comment on the line and move on — do not force it.\n"
        f"6. When run_verify (and run_build if applicable) pass, stop calling tools and reply with "
        f"a short summary of what you fixed and any tmb-uncertain items left."
    )
    summary, usage, hit_max = agent.run(system_prompt() + _AGENT_ADDENDUM, goal)
    if verbose:
        tag = "max-steps" if hit_max else "done"
        print(f"[agent] {tag} after {agent.steps} steps; tokens "
              f"in={agent.usage['in']} out={agent.usage['out']}")
    return {
        "log": [{"round": agent.steps, "passed": not hit_max, "agent": True,
                 "summary": (summary or "")[:2000], "hit_max": hit_max}],
        "summary": (summary or "")[:2000],
        "hit_max": hit_max,
        "steps": agent.steps,
        "usage": agent.usage,
        "transcript": str(transcript),
        "memory_log": agent.memory_log,
    }