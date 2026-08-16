"""Tools the agent can call during the agentic heal/fix loop.

Scoped to one job: reads from out_root (the migrated tree) with src_root fallback;
writes go to out_root (never source directly — --apply copies back at the end).
Stdlib only."""
import os, re, json, subprocess, shlex
from pathlib import Path
from . import skills as sk_mod

MAX_READ = 8000
MAX_GREP = 40
BUILD_TIMEOUT = 600
MAX_SUBAGENT_DEPTH = 1   # parent (depth 0) may spawn; children may not


def _spawn_schema():
    return {"type": "function", "function": {
        "name": "spawn_subagent",
        "description": ("Spawn a delegated sub-agent with its own tool loop to work on an "
                        "isolated subtask (e.g. 'fix all compile errors in the persistence "
                        "layer', 'investigate why X fails'). The sub-agent gets the same "
                        "read/write/grep/build/verify tools but cannot spawn further. "
                        "Returns the sub-agent's final summary."),
        "parameters": {"type": "object",
                       "properties": {"task": {"type": "string", "description": "the subtask"}},
                       "required": ["task"]}}}


def schemas():
    """OpenAI function-tool definitions."""
    return [
        {"type": "function", "function": {
            "name": "read_file",
            "description": "Read a file from the migrated out/ tree (fallback to source if not yet migrated). Returns content (truncated).",
            "parameters": {"type": "object",
                           "properties": {"path": {"type": "string", "description": "project-relative path"}},
                           "required": ["path"]}}},
        {"type": "function", "function": {
            "name": "write_file",
            "description": "Write full content to a file in the out/ tree. Overwrites. Use for fixes.",
            "parameters": {"type": "object",
                           "properties": {"path": {"type": "string"},
                                          "content": {"type": "string", "description": "full file content"}},
                           "required": ["path", "content"]}}},
        {"type": "function", "function": {
            "name": "list_dir",
            "description": "List files under a directory in out/ (recursive).",
            "parameters": {"type": "object",
                           "properties": {"path": {"type": "string", "description": "subdir under out/, empty for root"}},
                           "required": []}}},
        {"type": "function", "function": {
            "name": "grep",
            "description": "Regex search across the out/ tree. Returns file:line:snippet matches.",
            "parameters": {"type": "object",
                           "properties": {"pattern": {"type": "string"},
                                          "path": {"type": "string", "description": "limit to subdir, optional"}},
                           "required": ["pattern"]}}},
        {"type": "function", "function": {
            "name": "run_build",
            "description": "Run a shell build/test command in the out/ tree. Returns exit code + output tail.",
            "parameters": {"type": "object",
                           "properties": {"command": {"type": "string", "description": "shell command"}},
                           "required": ["command"]}}},
        {"type": "function", "function": {
            "name": "run_verify",
            "description": "Run the skill's verify.py (residual-SDK scan / sqlfluff / pglast) on out/. Returns ok + output.",
            "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {
            "name": "read_plan",
            "description": "Read the current plan.json (items, build_changes, risks, heal).",
            "parameters": {"type": "object", "properties": {}, "required": []}}},
    ]


class Tools:
    def __init__(self, out_root, src_root, plan, skill, *, verbose=False,
                 can_spawn=False, model=None, max_steps=12, depth=0):
        self.out_root = Path(out_root).resolve()
        self.src_root = Path(src_root).resolve()
        self.plan = plan
        self.skill = skill
        self.verbose = verbose
        self.can_spawn = can_spawn
        self.model = model
        self.max_steps = max_steps
        self.depth = depth

    def schemas(self):
        s = schemas()
        if self.can_spawn and self.depth < MAX_SUBAGENT_DEPTH:
            s = s + [_spawn_schema()]
        return s

    def dispatch(self, name, args_json):
        try:
            args = json.loads(args_json) if args_json else {}
        except Exception:
            args = {}
        fn = getattr(self, "_t_" + name, None)
        if not fn:
            return f"ERROR: unknown tool {name}"
        try:
            return fn(args)
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}"

    # --- implementations ---
    def _resolve(self, rel):
        p = self.out_root / rel
        if p.exists():
            return p
        p = self.src_root / rel
        if p.exists():
            return p
        return None

    def _t_read_file(self, args):
        rel = args.get("path", "")
        p = self._resolve(rel)
        if not p:
            return f"ERROR: file not found: {rel}"
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if len(txt) > MAX_READ:
            txt = txt[:MAX_READ] + f"\n...[truncated {len(txt) - MAX_READ} chars]"
        return txt

    def _t_write_file(self, args):
        rel = args.get("path", "")
        content = args.get("content", "")
        p = self.out_root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"wrote {rel} ({len(content)} bytes)"

    def _t_list_dir(self, args):
        rel = args.get("path", "")
        base = self.out_root / rel if rel else self.out_root
        if not base.exists():
            return f"ERROR: dir not found: {rel}"
        out = []
        for dp, dn, fn in os.walk(base):
            if ".git" in dp or "__pycache__" in dp:
                continue
            for f in fn:
                out.append(os.path.relpath(os.path.join(dp, f), self.out_root))
        out.sort()
        return "\n".join(out[:300]) or "(empty)"

    def _t_grep(self, args):
        pat = args.get("pattern", "")
        rel = args.get("path", "")
        try:
            rx = re.compile(pat)
        except re.error as e:
            return f"ERROR: bad regex: {e}"
        base = self.out_root / rel if rel else self.out_root
        hits = []
        if base.exists():
            for dp, dn, fn in os.walk(base):
                if ".git" in dp or "__pycache__" in dp or ".tmb" in dp:
                    continue
                for f in fn:
                    if f.endswith((".pyc", ".class", ".o", ".so", ".a")):
                        continue
                    p = os.path.join(dp, f)
                    try:
                        for i, line in enumerate(open(p, encoding="utf-8", errors="ignore"), 1):
                            if rx.search(line):
                                rp = os.path.relpath(p, self.out_root)
                                hits.append(f"{rp}:{i}: {line.strip()[:120]}")
                                if len(hits) >= MAX_GREP:
                                    return "\n".join(hits)
                    except Exception:
                        continue
        return "\n".join(hits) if hits else "(no matches)"

    def _t_run_build(self, args):
        cmd = args.get("command", "")
        if not cmd:
            return "ERROR: empty command"
        try:
            r = subprocess.run(cmd, shell=True, cwd=str(self.out_root),
                               capture_output=True, text=True, timeout=BUILD_TIMEOUT)
            out = (r.stdout or "") + (r.stderr or "")
            return f"rc={r.returncode}\n" + out[-2000:]
        except subprocess.TimeoutExpired:
            return f"rc=124\n[timeout after {BUILD_TIMEOUT}s]"
        except Exception as e:
            return f"rc=1\n[run error: {e}]"

    def _t_run_verify(self, args):
        vscript = self.skill["dir"] / "scripts" / "verify.py"
        if not vscript.exists():
            return "ok=true\n(no verify.py for skill)"
        try:
            r = subprocess.run(["python3", str(vscript), str(self.out_root)],
                               capture_output=True, text=True, timeout=300)
            out = (r.stdout or "") + (r.stderr or "")
            return f"ok={'true' if r.returncode == 0 else 'false'}\n{out[-1500:]}"
        except Exception as e:
            return f"ok=false\n[verify failed to run: {e}]"

    def _t_read_plan(self, args):
        return json.dumps(self.plan, indent=2, ensure_ascii=False)[:MAX_READ]

    def _t_spawn_subagent(self, args):
        """Spawn a depth-limited child agent on an isolated subtask."""
        if not self.can_spawn or self.depth >= MAX_SUBAGENT_DEPTH:
            return "ERROR: sub-agent spawning not permitted at this depth"
        from .agent import Agent
        from .prompts import system_prompt
        task = args.get("task", "").strip()
        if not task:
            return "ERROR: empty task"
        child_tools = Tools(self.out_root, self.src_root, self.plan, self.skill,
                            verbose=self.verbose, can_spawn=False, depth=self.depth + 1)
        child = Agent(child_tools, model=self.model, max_steps=self.max_steps,
                      verbose=self.verbose, transcript_path=None)
        summary, usage, hit_max = child.run(system_prompt(), task)
        body = (summary or "")[:1500]
        return (f"subagent(depth={self.depth + 1}, steps={child.steps}, "
                f"hit_max={hit_max}, tokens_in={child.usage['in']} "
                f"out={child.usage['out']}):\n{body}")