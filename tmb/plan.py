"""Plan phase: overview + file list -> LLM -> plan.json + plan.md + test-plan.md.

plan.md is rendered locally from plan.json (no LLM) to avoid format drift.
test-plan.md is LLM-generated from plan.json.
"""
import json
from pathlib import Path
from . import inventory, prompts, skills as sk_mod, llm


def run(path, skill, out_dir, overview, *, model=None, verbose=False):
    path = Path(path).resolve()
    file_list = inventory.file_list_for_plan(path, skill)
    guide = sk_mod.domain_guide_text(skill)

    tmpl = prompts.load_prompt("02-plan.md")
    user = prompts.fill(tmpl,
        RECIPE=skill["fm"].get("recipe", ""),
        TARGET=skill["fm"].get("target", ""),
        OVERVIEW=overview,
        FILE_LIST=json.dumps(file_list, indent=2, ensure_ascii=False),
        DOMAIN_GUIDE=guide,
        INCLUDE="",
        EXCLUDE="",
    )
    if verbose:
        print(f"[plan] {len(file_list)} candidate files; calling model...")
    content, usage = llm.ask(prompts.system_prompt(), user, model=model)
    plan = prompts.extract_json(content)
    out_dir = Path(out_dir)
    (out_dir / "plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False))
    (out_dir / "plan.md").write_text(render_plan_md(plan))
    if verbose:
        print(f"[plan] wrote plan.json + plan.md  (tokens: {_tok(usage)})")

    # test plan
    testplan_md = run_testplan(plan, path, skill, out_dir, model=model, verbose=verbose)
    return plan, usage


def run_testplan(plan, path, skill, out_dir, *, model=None, verbose=False):
    guide = sk_mod.domain_guide_text(skill)
    info = (f"Build system detected from manifests; project root: {path}. "
            f"Skill languages: {skill['fm'].get('languages','')}. "
            f"Target: {skill['fm'].get('target','')}.")
    tmpl = prompts.load_prompt("03-testplan.md")
    user = prompts.fill(tmpl,
        PLAN_JSON=json.dumps(plan, indent=2, ensure_ascii=False),
        PROJECT_INFO=info,
        DOMAIN_GUIDE=guide,
    )
    content, usage = llm.ask(prompts.system_prompt(), user, model=model)
    (Path(out_dir) / "test-plan.md").write_text(content)
    if verbose:
        print(f"[plan] wrote test-plan.md  (tokens: {_tok(usage)})")
    return content


def render_plan_md(plan):
    """Local render of plan.json -> human-readable Markdown."""
    L = []
    L.append(f"# Migration plan — {plan.get('recipe','')}")
    L.append("")
    L.append(f"**Target:** {plan.get('target','')}")
    L.append("")
    L.append(f"**Scope:** {', '.join(plan.get('scope',[]))}")
    L.append("")
    L.append(f"**Strategy:** {plan.get('strategy','')}")
    L.append("")
    order = plan.get("order", [])
    if order:
        L.append(f"**Order:** {' ➜ '.join(order)}")
        L.append("")
    bc = plan.get("build_changes", [])
    if bc:
        L.append("## Build / dependency / connection changes")
        L.append("")
        L.append("| file | change | risk |")
        L.append("|---|---|---|")
        for b in bc:
            L.append(f"| `{b.get('file','')}` | {b.get('change','')} | {b.get('risk','')} |")
        L.append("")
    items = plan.get("items", [])
    if items:
        L.append("## Items")
        L.append("")
        L.append("| level | path | language | change | risk |")
        L.append("|---|---|---|---|---|")
        for it in items:
            L.append(f"| {it.get('level','')} | `{it.get('path','')}` | {it.get('language','')} | {it.get('change','')} | {it.get('risk','')} |")
        L.append("")
    creates = plan.get("creates", [])
    if creates:
        L.append("## Creates (net-new files)")
        L.append("")
        L.append("| kind | path | language | change | risk |")
        L.append("|---|---|---|---|---|")
        for c in creates:
            L.append(f"| {c.get('kind','')} | `{c.get('path','')}` | {c.get('language','')} | {c.get('change','')} | {c.get('risk','')} |")
        L.append("")
    services = plan.get("services", [])
    if services:
        L.append("## Services (decomposition)")
        L.append("")
        L.append("| service | source roots | db owner | contracts | depends on |")
        L.append("|---|---|---|---|---|")
        for s in services:
            roots = s.get("source_roots", s.get("roots", []))
            L.append(f"| {s.get('name','')} | {', '.join(roots) if isinstance(roots, list) else roots} | "
                     f"{s.get('db_owner','')} | {s.get('contracts','')} | {s.get('depends_on','')} |")
        L.append("")
    risks = plan.get("risks", [])
    if risks:
        L.append("## Risks (red — manual)")
        L.append("")
        L.append("| severity | point | min human step |")
        L.append("|---|---|---|")
        for r in risks:
            L.append(f"| {r.get('severity','')} | {r.get('point','')} | {r.get('min_human_step','')} |")
        L.append("")
    heal = plan.get("heal", {})
    if heal:
        L.append("## Heal config")
        L.append("")
        L.append(f"- build: `{heal.get('build','')}`")
        L.append(f"- test: `{heal.get('test','')}`")
        L.append(f"- rounds: {heal.get('rounds','')}")
        L.append("")
    return "\n".join(L)


def _tok(usage):
    if not usage:
        return "n/a"
    return f"in={usage.get('prompt_tokens','?')} out={usage.get('completion_tokens','?')}"