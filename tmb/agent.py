"""Tool-use agent loop: the harness core.

Model proposes tool calls -> Tools dispatch -> result fed back -> repeat until
the model returns content with no tool calls (done) or max_steps is hit.
Supports resume from a saved transcript.
"""
import json
from pathlib import Path
from . import llm, memory
from .llm import LLMError


class Agent:
    def __init__(self, tools, *, model=None, max_steps=24, verbose=False,
                 transcript_path=None, mem_threshold=32000, mem_keep=6000):
        self.tools = tools
        self.model = model
        self.max_steps = max_steps
        self.verbose = verbose
        self.transcript_path = Path(transcript_path) if transcript_path else None
        self.mem_threshold = mem_threshold
        self.mem_keep = mem_keep
        self.messages = []
        self.usage = {"in": 0, "out": 0}
        self.steps = 0
        self.hit_max = False
        self.memory_log = []

    def _acc(self, u):
        if u:
            self.usage["in"] += u.get("prompt_tokens", 0) or 0
            self.usage["out"] += u.get("completion_tokens", 0) or 0

    def _save(self):
        if self.transcript_path:
            self.transcript_path.write_text(
                json.dumps(self.messages, indent=2, ensure_ascii=False))
            mem_path = self.transcript_path.with_name("agent_memory.json")
            mem_path.write_text(json.dumps(self.memory_log, indent=2, ensure_ascii=False))

    def _maybe_compress(self):
        if self.mem_threshold <= 0:
            return
        est = memory.estimate_tokens(self.messages)
        if est <= self.mem_threshold:
            return
        new_msgs, rec = memory.compress(self.messages,
                                        keep_tokens=self.mem_keep, model=self.model)
        if rec:
            rec["step"] = self.steps
            self.memory_log.append(rec)
            self.messages = new_msgs
            if self.verbose:
                print(f"[agent] memory compressed: {rec['before_tokens']}->"
                      f"{rec['after_tokens']} tokens "
                      f"(dropped {rec['dropped_turns']} turns, kept {rec['kept_turns']})")

    def run(self, system, user, *, resume=False):
        """Run the agent loop. If resume, continue from loaded self.messages."""
        if not resume:
            self.messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ]
            self._save()
        if self.verbose:
            print(f"[agent] starting ({'resume' if resume else 'fresh'}, "
                  f"{len(self.messages)} prior msgs, max_steps={self.max_steps}, "
                  f"mem_threshold={self.mem_threshold})")
        content = ""
        for step in range(self.max_steps):
            self.steps = step + 1
            self._maybe_compress()
            try:
                content, tool_calls, usage = llm.chat_tools(
                    self.messages, self.tools.schemas(),
                    model=self.model, temperature=0.1)
            except LLMError as e:
                return f"[agent] LLM error: {e}", self.usage, True
            self._acc(usage)
            if not tool_calls:
                self.messages.append({"role": "assistant", "content": content})
                self._save()
                if self.verbose:
                    print(f"[agent] step {self.steps}: done (no tool call).")
                self.hit_max = False
                return content, self.usage, False
            # assistant turn with tool calls
            self.messages.append({
                "role": "assistant",
                "content": content or "",
                "tool_calls": tool_calls,
            })
            if self.verbose:
                names = ", ".join(tc["function"]["name"] for tc in tool_calls)
                print(f"[agent] step {self.steps}: calls [{names}]")
            for tc in tool_calls:
                name = tc["function"]["name"]
                args = tc["function"].get("arguments", "")
                result = self.tools.dispatch(name, args)
                if self.verbose:
                    print(f"[agent]   {name}({args[:80]}) -> {result[:80].strip()}")
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result,
                })
            self._save()
        # max steps reached
        self.hit_max = True
        self.messages.append({"role": "assistant",
                              "content": content or "[max steps reached]"})
        self._save()
        if self.verbose:
            print(f"[agent] hit max_steps={self.max_steps}")
        return content or "[max steps reached]", self.usage, True

    @classmethod
    def load_transcript(cls, path):
        path = Path(path)
        if not path.exists():
            return []
        return json.loads(path.read_text())