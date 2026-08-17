"""tmb.memory: token estimation, turn grouping, compression (mocked summarize)."""
from tmb import memory


def m(role, content="", **extra):
    d = {"role": role, "content": content}
    d.update(extra)
    return d


def tool_msg(call_id="t1", name="read_file", args='{"path":"a.py"}'):
    return m("assistant", "",
             tool_calls=[{"id": call_id, "type": "function",
                          "function": {"name": name, "arguments": args}}])


# --- estimate_tokens ---

def test_estimate_tokens_counts_chars_and_tool_calls():
    msgs = [m("user", "a" * 40), m("system", "b" * 4)]
    # (40//4 + 12) + (4//4 + 12)
    assert memory.estimate_tokens(msgs) == 35


def test_estimate_tokens_includes_tool_arguments():
    msgs = [tool_msg(), m("tool", "", tool_call_id="t1")]
    n = memory.estimate_tokens(msgs)
    # tool_msg: 0 content + (15//4=3 arg tokens + 20 tool overhead) + 12 base = 35
    # tool result: 0 content + 12 base = 12  -> 47 total. The 3 arg-char tokens are
    # the only thing distinguishing this from a bare tool_call, so pin the exact
    # count (an impl that drops len(arguments)//4 would return 44, not 47).
    assert n == 47


# --- split_turns ---

def test_split_turns_keeps_tool_pairs_together():
    msgs = [
        m("system", "s"),
        m("user", "u"),
        tool_msg("t1"),
        m("tool", "res1", tool_call_id="t1"),
        tool_msg("t2"),
        m("tool", "res2", tool_call_id="t2"),
        m("assistant", "done"),
    ]
    turns = memory.split_turns(msgs)
    # [system], [user], [assistant tool_call + 2 tool results], [assistant done]
    assert len(turns) == 4
    assert all(x["role"] == "tool" for x in turns[2][1:3])
    assert turns[3] == [m("assistant", "done")]


def test_split_turns_single_user_no_split():
    assert len(memory.split_turns([m("user", "hi")])) == 1


def test_split_turns_consecutive_assistants_split():
    """Two assistant messages in a row each start a new turn."""
    msgs = [m("system", "s"), m("assistant", "a1"), m("assistant", "a2")]
    turns = memory.split_turns(msgs)
    assert len(turns) == 3
    assert turns[1] == [m("assistant", "a1")]
    assert turns[2] == [m("assistant", "a2")]


def test_estimate_tokens_none_content_is_safe():
    """A message with content=None (e.g. assistant with only tool_calls) is safe."""
    msgs = [m("assistant", None, tool_calls=[{"id": "t1", "type": "function",
              "function": {"name": "x", "arguments": "{}"}}])]
    # must not raise; counts tool overhead + per-message base only
    n = memory.estimate_tokens(msgs)
    assert n == 32  # 20 tool overhead + 12 msg base; locks in the +12 base


# --- compress ---

def test_compress_small_messages_noop():
    msgs = [m("system", "s"), m("user", "u"), m("assistant", "a")]
    out, rec = memory.compress(msgs, keep_tokens=6000)
    assert out is msgs and rec is None


def test_compress_summarizes_old_turns(monkeypatch):
    def fake_ask(system, user, **kw):
        assert "compress" in system.lower()
        return "COMPACTED NOTES", None

    monkeypatch.setattr("tmb.memory.llm.ask", fake_ask)
    msgs = [
        m("system", "sys"),
        m("user", "goal"),
    ]
    for i in range(6):
        msgs.append(tool_msg("t%d" % i, name="grep", args='{"pattern":"x"}'))
        msgs.append(m("tool", "big result " + ("z" * 400), tool_call_id="t%d" % i))
    msgs.append(m("assistant", "final"))

    out, rec = memory.compress(msgs, keep_tokens=200)
    assert rec is not None
    assert rec["dropped_turns"] > 0
    # preamble (system + goal) preserved verbatim
    assert out[0] == m("system", "sys")
    assert out[1] == m("user", "goal")
    # a single memory assistant message inserted right after the preamble
    assert out[2]["role"] == "assistant"
    assert "Compacted memory" in out[2]["content"]
    # recent turns kept at the tail (final assistant message last)
    assert out[-1] == m("assistant", "final")
    # token count dropped
    assert rec["after_tokens"] < rec["before_tokens"]


def test_compress_keeps_everything_when_keep_tokens_large():
    msgs = [m("system", "s"), m("user", "u")]
    for i in range(4):
        msgs.append(tool_msg("t%d" % i))
        msgs.append(m("tool", "r" * 100, tool_call_id="t%d" % i))
    out, rec = memory.compress(msgs, keep_tokens=10_000_000)
    assert rec is None and out is msgs


def test_summarize_handles_empty_text():
    assert memory.summarize([]) == ""


def test_summarize_returns_failure_note_on_llm_error(monkeypatch):
    """When the compression LLM call raises, summarize degrades to a note
    instead of propagating — the agent loop must not crash on a bad summarizer."""
    def boom(system, user, **kw):
        raise RuntimeError("summarizer down")

    monkeypatch.setattr("tmb.memory.llm.ask", boom)
    turns = [[m("assistant", "a" * 200)], [m("tool", "b" * 200)]]
    out = memory.summarize(turns, model="x")
    assert "compression failed" in out
    assert "2 turns dropped" in out


def test_compress_noop_when_all_turns_kept(monkeypatch):
    """>4 messages but every body turn fits inside keep_tokens -> nothing dropped,
    returns the original list unchanged with no record."""
    def must_not_call(system, user, **kw):
        raise AssertionError("llm.ask must not be called when nothing is dropped")

    monkeypatch.setattr("tmb.memory.llm.ask", must_not_call)
    msgs = [m("system", "s"), m("user", "u")]
    for i in range(4):
        msgs.append(m("assistant", "tiny %d" % i))
    out, rec = memory.compress(msgs, keep_tokens=10_000_000)
    assert rec is None and out is msgs


def test_compress_records_token_drop_and_preview(monkeypatch):
    monkeypatch.setattr("tmb.memory.llm.ask",
                        lambda system, user, **kw: ("COMPACTED PREVIEW BODY", None))
    msgs = [m("system", "sys"), m("user", "goal")]
    for i in range(6):
        msgs.append(tool_msg("t%d" % i, name="grep", args='{"pattern":"x"}'))
        msgs.append(m("tool", "z" * 400, tool_call_id="t%d" % i))
    msgs.append(m("assistant", "final"))
    _, rec = memory.compress(msgs, keep_tokens=150)
    assert rec is not None
    assert rec["dropped_turns"] >= 1 and rec["kept_turns"] >= 1
    assert rec["before_tokens"] > rec["after_tokens"]
    assert "COMPACTED PREVIEW BODY" in rec["summary_preview"]


def test_compress_never_drops_preamble(monkeypatch):
    """system + original goal (messages[:2]) are always preserved verbatim,
    regardless of how aggressive keep_tokens is."""
    monkeypatch.setattr("tmb.memory.llm.ask",
                        lambda system, user, **kw: ("notes", None))
    msgs = [m("system", "THE SYSTEM"), m("user", "THE GOAL")]
    for i in range(8):
        msgs.append(tool_msg("t%d" % i))
        msgs.append(m("tool", "r" * 500, tool_call_id="t%d" % i))
    out, _ = memory.compress(msgs, keep_tokens=0)
    assert out[0] == m("system", "THE SYSTEM")
    assert out[1] == m("user", "THE GOAL")
