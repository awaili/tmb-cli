"""Assess phase: local inventory -> LLM -> overview.md."""
import json
from pathlib import Path
from . import inventory, prompts, skills as sk_mod, llm


def run(path, skill, out_dir, *, model=None, verbose=False):
    path = Path(path).resolve()
    scan = inventory.scan(path)

    # domain guide: for code skills use all guides concatenated; for SQL use sql.md
    guide = sk_mod.domain_guide_text(skill)

    tmpl = prompts.load_prompt("01-assess.md")
    user = prompts.fill(tmpl,
        PROJECT_PATH=str(path),
        RECIPE=f"{skill['fm'].get('recipe','')} -> {skill['fm'].get('target','')}",
        INVENTORY=json.dumps(scan["inventory"], indent=2, ensure_ascii=False),
        MANIFESTS=scan["manifests"],
        LEGACY_MARKERS=scan["markers"],
        DOMAIN_GUIDE=guide,
    )
    if verbose:
        print(f"[assess] scanning {scan['inventory']['total_files']} files; calling model...")
    content, usage = llm.ask(prompts.system_prompt(), user, model=model)
    (Path(out_dir) / "overview.md").write_text(content)
    if verbose:
        print(f"[assess] wrote {out_dir}/overview.md  (tokens: {_tok(usage)})")
    return content, usage, scan


def _tok(usage):
    if not usage:
        return "n/a"
    return f"in={usage.get('prompt_tokens','?')} out={usage.get('completion_tokens','?')}"