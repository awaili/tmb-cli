"""Report phase: plan + transform state -> LLM -> report.md."""
import os, re, json, subprocess
from pathlib import Path
from . import prompts, skills as sk_mod, llm


def run(job_dir, *, model=None, verbose=False):
    job_dir = Path(job_dir)
    plan = json.loads((job_dir / "plan.json").read_text())
    state = json.loads((job_dir / "transform.json").read_text()) if (job_dir / "transform.json").exists() else {}
    skill_id = plan.get("recipe", "")
    skill = sk_mod.get_skill(skill_id)

    changes = state.get("changes", [])
    ch_lines = []
    for c in changes:
        ch_lines.append(f"- [{c['level']}] {c['path']} (+{c.get('plus',0)}/-{c.get('minus',0)})"
                        f" healed={c.get('healed',False)} rounds={c.get('heal_rounds',0)}")
    changes_txt = "\n".join(ch_lines) or "(none)"

    verify = state.get("verify", {})
    heal_log = state.get("heal_log", [])
    bt = []
    if heal_log:
        last = heal_log[-1]
        bt.append(f"Final heal round: {last.get('round','?')} passed={last.get('passed', False)}")
        if "errors" in last:
            bt.append("Last errors:\n" + last["errors"][-1500:])
    bt.append(f"Skill verify.py: {'PASS' if verify.get('ok') else 'FAIL'}")
    if verify.get("output"):
        bt.append("verify output:\n" + verify["output"][-1500:])
    bt_txt = "\n\n".join(bt) or "(no build/test run)"

    uncertain = _scan_uncertain(state.get("out_root"), job_dir)
    uncertain_txt = "\n".join(uncertain) if uncertain else "(none)"

    usage = state.get("usage", {})
    stats = (f"files changed: {len(changes)}; "
             f"tokens in={usage.get('in','?')} out={usage.get('out','?')}; "
             f"applied={state.get('applied', False)}; "
             f"verify={'PASS' if verify.get('ok') else 'FAIL'}")

    tmpl = prompts.load_prompt("06-summary.md")
    user = prompts.fill(tmpl,
        PLAN_JSON=json.dumps(plan, indent=2, ensure_ascii=False),
        CHANGES=changes_txt,
        BUILD_TEST_RESULT=bt_txt,
        UNCERTAIN=uncertain_txt,
        STATS=stats,
    )
    content, u = llm.ask(prompts.system_prompt(), user, model=model)
    (job_dir / "report.md").write_text(content)
    if verbose:
        print(f"[report] wrote {job_dir}/report.md")
    return content


def _scan_uncertain(out_root, job_dir):
    """Find tmb-uncertain markers in the output tree."""
    hits = []
    out_root = Path(out_root) if out_root else (job_dir / "out")
    if not out_root.exists():
        return hits
    rx = re.compile(r"tmb-uncertain:\s*(.+)")
    for dp, dn, fn in os.walk(out_root):
        if ".tmb" in dp or ".git" in dp:
            continue
        for f in fn:
            if f.endswith((".pyc", ".class", ".o", ".so", ".a")):
                continue
            p = os.path.join(dp, f)
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            for m in rx.finditer(txt):
                ln = txt.count("\n", 0, m.start()) + 1
                rel = os.path.relpath(p, out_root)
                hits.append(f"{rel}:{ln}: {m.group(1).strip()[:120]}")
    return hits