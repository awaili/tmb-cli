"""Engine prompt loading + {{PLACEHOLDER}} filling. Stdlib only."""
import re
from .skills import PROMPTS_DIR


def extract_body(text):
    """Phase prompt files have a header + '## Placeholders' section, then '## Body'
    followed by the actual prompt. Return everything after '## Body'."""
    parts = re.split(r"\n## Body\n", text, maxsplit=1)
    return parts[1] if len(parts) == 2 else text


def load_prompt(name):
    """Load a phase prompt file (e.g. '01-assess.md') and return its body."""
    text = (PROMPTS_DIR / name).read_text()
    return extract_body(text)


def system_prompt():
    """Load 00-system.md and return its body as the system prompt."""
    return extract_body((PROMPTS_DIR / "00-system.md").read_text())


def fill(template, **kw):
    """Replace {{NAME}} placeholders via string replacement (literal braces safe)."""
    for k, v in kw.items():
        template = template.replace("{{" + k + "}}", str(v) if v is not None else "")
    return template


def strip_fences(text):
    """If the model wrapped its whole output in a ``` fence, strip it.
    Only strips when the entire output is fenced (first line starts with ```)."""
    t = text
    if t.startswith("```"):
        lines = t.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        t = "\n".join(lines)
        if text.endswith("\n") and not t.endswith("\n"):
            t += "\n"
    return t


def extract_json(text):
    """Extract the first balanced JSON object/array from text (handles fences + prose)."""
    t = strip_fences(text)
    start = None
    for i, ch in enumerate(t):
        if ch in "{[":
            start = i
            break
    if start is None:
        raise ValueError("no JSON found in model output")
    open_ch = t[start]
    close_ch = "}" if open_ch == "{" else "]"
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(t)):
        ch = t[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                import json
                return json.loads(t[start:i + 1])
    raise ValueError("unbalanced JSON in model output")