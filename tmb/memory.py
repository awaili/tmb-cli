"""Agent memory + compression.

The agent's working memory is its `messages` list. Tool results (file contents,
build logs, grep output) accumulate and can blow the context window. When the
estimated token count exceeds a threshold, older complete turns are summarized
into a single compact "memory" block; the system prompt, the original goal, and
the most recent turns are kept verbatim. Tool_call/tool_result pairs are never
split (compression works on whole turns), so the message stream stays valid.

Stdlib only; token counts are a char/4 heuristic (good enough for triggering)."""
from . import llm

SUMMARY_SYSTEM = (
    "You compress an agent's prior conversation into a compact memory block. "
    "Preserve: the goal, key decisions, files read/written and why, errors seen "
    "and fixes applied, outstanding problems, any tmb-uncertain items, and the "
    "current state of build/verify. Drop verbose file contents and raw log dumps — "
    "keep only facts and outcomes. Be terse; use short bullet lines. Output ONLY "
    "the memory notes, no preamble."
)


def estimate_tokens(messages):
    n = 0
    for m in messages:
        c = m.get("content") or ""
        n += len(c) // 4
        for tc in m.get("tool_calls") or []:
            n += len(tc.get("function", {}).get("arguments", "")) // 4 + 20
        n += 12
    return n


def split_turns(messages):
    """Group messages into turns. A turn = one assistant message + any following
    tool messages; user/system messages are their own turn. Tool_call/result
    pairs always stay within the same turn."""
    turns = []
    cur = []
    for m in messages:
        if m.get("role") == "assistant" and cur:
            turns.append(cur)
            cur = []
        cur.append(m)
    if cur:
        turns.append(cur)
    return turns


def _flatten(turns):
    out = []
    for t in turns:
        out.extend(t)
    return out


def _render(turns):
    lines = []
    for t in turns:
        for m in t:
            role = m.get("role")
            content = (m.get("content") or "").strip()
            if m.get("tool_calls"):
                names = ",".join(tc["function"]["name"] for tc in m["tool_calls"])
                content += f" [tool_calls: {names}]"
            if role == "tool":
                content = f"(tool result) {content[:300]}"
            lines.append(f"### {role}:\n{content[:1200]}")
    return "\n\n".join(lines)


def summarize(dropped_turns, *, model=None):
    text = _render(dropped_turns)
    if not text.strip():
        return ""
    try:
        summary, _ = llm.ask(SUMMARY_SYSTEM,
                             f"Compress this prior agent progress into memory notes:\n\n{text}",
                             model=model, temperature=0.0, max_tokens=1200)
        return summary.strip()
    except Exception as e:
        return f"(compression failed: {e}; {len(dropped_turns)} turns dropped)"


def compress(messages, *, keep_tokens, model=None):
    """Compress `messages` when too large. Always keep messages[:2] (system +
    goal). Keep the most recent body turns up to `keep_tokens`; summarize the
    rest into one assistant 'memory' message. Returns (new_messages, record|None).
    """
    if len(messages) <= 4:
        return messages, None
    preamble = messages[:2]          # system + original user goal
    body = messages[2:]
    body_turns = split_turns(body)

    kept = []
    tok = 0
    for t in reversed(body_turns):
        tk = estimate_tokens(t)
        if kept and tok >= keep_tokens:
            break
        kept.append(t)
        tok += tk
    kept.reverse()
    dropped = body_turns[:len(body_turns) - len(kept)]
    if not dropped:
        return messages, None

    summary = summarize(dropped, model=model)
    memory_msg = {
        "role": "assistant",
        "content": f"## Compacted memory (prior agent progress, turns 1-{len(dropped)})\n{summary}\n## End memory — recent turns follow.",
    }
    new_messages = preamble + [memory_msg] + _flatten(kept)
    record = {
        "dropped_turns": len(dropped),
        "kept_turns": len(kept),
        "before_tokens": estimate_tokens(messages),
        "after_tokens": estimate_tokens(new_messages),
        "summary_preview": summary[:300],
    }
    return new_messages, record