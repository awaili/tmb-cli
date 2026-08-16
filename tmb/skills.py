"""Skill discovery + frontmatter parsing + shared-prompt/domain loading.

Skills live in ../skills/<id>/SKILL.md. Engine prompts in ../prompts/.
Domain guides in ../domains/. All resolved relative to the repo root.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO / "skills"
PROMPTS_DIR = REPO / "prompts"
DOMAINS_DIR = REPO / "domains"


def parse_frontmatter(text):
    """Parse a simple YAML frontmatter (flat: scalars, quoted scalars, bracket lists)."""
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}, text
    fm_text = m.group(1)
    body = text[m.end():]
    fm = {}
    for line in fm_text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip()
        v = v.strip()
        if v.startswith("[") and v.endswith("]"):
            v = [x.strip().strip('"').strip("'") for x in v[1:-1].split(",") if x.strip()]
        elif (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
            v = v[1:-1]
        fm[k] = v
    return fm, body


def list_skills():
    out = []
    for d in sorted(SKILLS_DIR.iterdir()) if SKILLS_DIR.exists() else []:
        if not d.is_dir():
            continue
        sk = d / "SKILL.md"
        if not sk.exists():
            continue
        fm, body = parse_frontmatter(sk.read_text())
        out.append({
            "id": d.name,
            "name": fm.get("name", d.name),
            "description": fm.get("description", ""),
            "target": fm.get("target", ""),
            "intensity": fm.get("intensity", ""),
            "languages": fm.get("languages", []),
            "fm": fm,
        })
    return out


def get_skill(skill_id):
    sk = SKILLS_DIR / skill_id / "SKILL.md"
    if not sk.exists():
        return None
    fm, body = parse_frontmatter(sk.read_text())
    return {"id": skill_id, "fm": fm, "body": body, "dir": SKILLS_DIR / skill_id}


def domain_guide_paths(skill):
    dg = skill["fm"].get("domain_guide")
    if isinstance(dg, str):
        dg = [dg] if dg else []
    return [REPO / p for p in dg]


def domain_guide_text(skill, language=None):
    """Return domain-guide text. For multi-language code skills, if language is
    given return just that guide; else concatenate all."""
    paths = domain_guide_paths(skill)
    if language and len(paths) > 1:
        want = REPO / f"domains/{language}.md"
        if want.exists():
            paths = [want]
    return "\n\n".join(p.read_text() for p in paths if p.exists())


def skill_languages(skill):
    langs = skill["fm"].get("languages", [])
    if isinstance(langs, str):
        langs = [langs]
    return langs