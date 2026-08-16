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
    # args '{"path":"a.py"}' = 15 chars -> 3 tokens + 20 tool overhead + 12 msg
    assert n > 30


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
    # a single memory assistant message inserted
    assert any("Compact" in x.get("content", "") for x in out[2:4])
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
