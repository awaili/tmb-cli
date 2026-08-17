"""tmb.agent: the tool-use loop with a mocked chat_tools backend."""
import json

import pytest

from tmb import agent as agent_mod
from tmb.agent import Agent


class StubTools:
    def __init__(self, result="ok"):
        self.calls = []
        self.result = result

    def schemas(self):
        return [{"type": "function", "function": {
            "name": "read_file", "parameters": {"type": "object", "properties": {}}}}]

    def dispatch(self, name, args_json):
        self.calls.append((name, args_json))
        return self.result


def tool_call(call_id="t1", name="read_file", args="{}"):
    return [{"id": call_id, "type": "function",
             "function": {"name": name, "arguments": args}}]


def test_agent_done_immediately(monkeypatch, tmp_path):
    monkeypatch.setattr("tmb.agent.llm.chat_tools",
                        lambda msgs, tools, **kw: ("all good", None, {"prompt_tokens": 1, "completion_tokens": 1}))
    tools = StubTools()
    a = Agent(tools, model="m", verbose=False, transcript_path=tmp_path / "t.json")
    summary, usage, hit_max = a.run("sys", "goal")
    assert summary == "all good"
    assert hit_max is False
    assert usage["in"] == 1
    assert tools.calls == []
    assert a.steps == 1
    # transcript saved with system + user + final assistant
    msgs = json.loads((tmp_path / "t.json").read_text())
    assert [x["role"] for x in msgs] == ["system", "user", "assistant"]


def test_agent_tool_then_done(monkeypatch, tmp_path):
    replies = iter([
        ("", tool_call("t1", "read_file", '{"path":"a.py"}'), None),
        ("fixed it", None, None),
    ])
    monkeypatch.setattr("tmb.agent.llm.chat_tools",
                        lambda msgs, tools, **kw: next(replies))
    tools = StubTools()
    a = Agent(tools, model="m", verbose=False, transcript_path=tmp_path / "t.json")
    summary, usage, hit_max = a.run("sys", "goal")
    assert summary == "fixed it"
    assert hit_max is False
    assert tools.calls == [("read_file", '{"path":"a.py"}')]
    # transcript contains assistant tool_calls + tool result, well-formed
    msgs = json.loads((tmp_path / "t.json").read_text())
    roles = [x["role"] for x in msgs]
    assert roles == ["system", "user", "assistant", "tool", "assistant"]
    assert msgs[2]["tool_calls"][0]["id"] == "t1"
    assert msgs[3]["tool_call_id"] == "t1"


def test_agent_hit_max(monkeypatch, tmp_path):
    def always_tools(msgs, tools, **kw):
        return ("", tool_call("t%d" % (len(msgs) + 1)), None)

    monkeypatch.setattr("tmb.agent.llm.chat_tools", always_tools)
    a = Agent(StubTools(), model="m", verbose=False, max_steps=3,
              transcript_path=tmp_path / "t.json")
    summary, usage, hit_max = a.run("sys", "goal")
    assert hit_max is True
    assert a.steps == 3
    assert "[max steps reached]" in (summary or "")
    # max-step marker appended so the transcript is a complete assistant turn
    msgs = json.loads((tmp_path / "t.json").read_text())
    assert msgs[-1]["role"] == "assistant"


def test_agent_transcript_roundtrip_and_resume(monkeypatch, tmp_path):
    path = tmp_path / "t.json"
    calls = {"n": 0}

    def chat(msgs, tools, **kw):
        calls["n"] += 1
        if calls["n"] <= 1:
            return "", tool_call("t1"), None
        return "final answer", None, None

    monkeypatch.setattr("tmb.agent.llm.chat_tools", chat)
    a = Agent(StubTools(), model="m", verbose=False, transcript_path=path)
    a.run("sys", "goal")
    saved = json.loads(path.read_text())

    # load_transcript must preserve the transcript's structure verbatim: the
    # role sequence and the tool_call_id linkage that the OpenAI streaming
    # contract requires. (load_transcript is just json.loads, so asserting
    # `loaded == saved` would be X==X and validate nothing about the format.)
    loaded = Agent.load_transcript(path)
    assert [x["role"] for x in loaded] == ["system", "user", "assistant", "tool", "assistant"]
    assert loaded[2]["tool_calls"][0]["id"] == "t1"
    assert loaded[3]["tool_call_id"] == "t1"
    assert loaded[2]["tool_calls"][0]["id"] == loaded[3]["tool_call_id"]

    # a fresh agent resumes from the transcript: messages reloaded, loop continues
    a2 = Agent(StubTools(), model="m", verbose=False, transcript_path=path)
    a2.messages = loaded
    summary, _, hit_max = a2.run("", "", resume=True)
    assert summary == "final answer"
    assert a2.steps == 1
    # the resumed transcript grew
    assert len(json.loads(path.read_text())) > len(saved)


def test_agent_llm_error_returns_gracefully(monkeypatch, tmp_path):
    from tmb.llm import LLMError

    def boom(msgs, tools, **kw):
        raise LLMError("gateway down")

    monkeypatch.setattr("tmb.agent.llm.chat_tools", boom)
    a = Agent(StubTools(), model="m", verbose=False, max_steps=5,
              transcript_path=tmp_path / "t.json")
    summary, _, hit_max = a.run("sys", "goal")
    assert "gateway down" in summary
    assert hit_max is True


def test_agent_memory_compression_triggered(monkeypatch, tmp_path):
    """Tiny mem_threshold forces compression mid-loop; memory_log populated."""
    monkeypatch.setattr("tmb.agent.llm.chat_tools",
                        lambda msgs, tools, **kw: ("", tool_call("t%d" % len(msgs)), None))
    monkeypatch.setattr("tmb.memory.llm.ask",
                        lambda system, user, **kw: ("compressed notes", None))
    a = Agent(StubTools(), model="m", verbose=False, max_steps=10,
              transcript_path=tmp_path / "t.json",
              mem_threshold=10, mem_keep=5)
    a.run("sys", "goal")
    assert a.memory_log, "compression should have fired"
    rec = a.memory_log[0]
    assert rec["after_tokens"] < rec["before_tokens"]
    # a compacted memory block is present in the transcript
    txt = (tmp_path / "t.json").read_text()
    assert "Compacted memory" in txt
