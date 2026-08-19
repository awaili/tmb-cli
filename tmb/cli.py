"""tmb CLI entry point. argparse subcommands dispatching to the phase modules."""
import os, sys, json, argparse, urllib.request
from pathlib import Path
from . import config, skills as sk_mod, assess, plan as plan_mod, transform, report, fsutil
from .llm import LLMError


def _tok(usage):
    if not usage:
        return "n/a"
    return f"in={usage.get('prompt_tokens','?')} out={usage.get('completion_tokens','?')}"


# ---------- commands ----------

def cmd_models(args):
    cfg = config.load()
    endpoint = cfg["endpoint"].rstrip("/") + "/models"
    try:
        headers = {}
        if cfg.get("api_key"):
            headers["Authorization"] = "Bearer " + cfg["api_key"]
        req = urllib.request.Request(endpoint, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode())
    except Exception as e:
        print(f"failed to reach gateway at {endpoint}: {e}", file=sys.stderr)
        return 1
    models = [m.get("id") for m in data.get("data", [])]
    cur = cfg["model"]
    for m in models:
        print(f"  {m}" + ("  (current)" if m == cur else ""))
    if not models:
        print("  (no models advertised by gateway)")
    return 0


def cmd_skills_list(args):
    skills = sk_mod.list_skills()
    if not skills:
        print("no skills found in skills/", file=sys.stderr)
        return 1
    for s in skills:
        langs = s.get("languages", [])
        langs = langs if isinstance(langs, list) else [langs]
        print(f"  {s['id']:28} [{','.join(langs)}]  {s['target']}")
    return 0


def cmd_skills_show(args):
    s = sk_mod.get_skill(args.skill_id)
    if not s:
        print(f"skill not found: {args.skill_id}", file=sys.stderr)
        return 1
    fm = s["fm"]
    print(f"id:          {s['id']}")
    print(f"name:        {fm.get('name','')}")
    print(f"target:      {fm.get('target','')}")
    print(f"intensity:   {fm.get('intensity','')}")
    print(f"languages:   {fm.get('languages','')}")
    print(f"scope:       {fm.get('scope','')}")
    print(f"base_guide:  {fm.get('base_guide','')}")
    print(f"domain_guide:{fm.get('domain_guide','')}")
    print(f"description: {fm.get('description','')}")
    return 0


def cmd_config(args):
    if args.action == "get":
        if args.key:
            print(config.get(args.key))
        else:
            for k, v in config.load().items():
                print(f"  {k} = {v}")
        return 0
    if args.action == "set":
        if not args.key or args.value is None:
            print("usage: tmb config set <key> <value>", file=sys.stderr)
            return 1
        cfg = config.set_kv(args.key, args.value)
        print(f"set {args.key} = {args.value}")
        return 0
    if args.action == "use":
        name = args.key
        presets = config.presets()
        if not name or name not in presets:
            print("usage: tmb config use <preset>", file=sys.stderr)
            print("presets:", file=sys.stderr)
            for n, p in presets.items():
                print(f"  {n:16} {p['endpoint']}  ({p['blurb']})", file=sys.stderr)
            return 1 if name else 0
        cfg = config.apply_preset(name)
        print(f"switched to backend '{name}': endpoint={cfg['endpoint']} model={cfg['model']}")
        if not cfg.get("api_key") and "tokenhub" in name:
            print("note: no api_key set — run: tmb config set api_key <your-TokenHub-API-Key>")
        return 0
    print("usage: tmb config get [key] | set <k> <v> | use <preset>", file=sys.stderr)
    return 1


def _load_skill(recipe_id):
    s = sk_mod.get_skill(recipe_id)
    if not s:
        print(f"unknown skill/recipe: {recipe_id}. Run `tmb skills list`.", file=sys.stderr)
        return None
    return s


def cmd_assess(args):
    skill = _load_skill(args.recipe)
    if not skill:
        return 1
    out_dir = Path(args.out) if args.out else fsutil.new_job_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[tmb] assess -> {out_dir}")
    try:
        overview, usage, scan = assess.run(args.path, skill, out_dir,
                                           model=args.model, verbose=True)
    except LLMError as e:
        print(f"LLM error: {e}", file=sys.stderr)
        return 1
    print(f"[tmb] done. overview.md written (tokens {_tok(usage)}). job: {out_dir}")
    return 0


def cmd_plan(args):
    skill = _load_skill(args.recipe)
    if not skill:
        return 1
    job_dir = Path(args.out) if args.out else fsutil.new_job_dir()
    job_dir.mkdir(parents=True, exist_ok=True)
    overview = ""
    ov_path = job_dir / "overview.md"
    if ov_path.exists():
        overview = ov_path.read_text()
    else:
        print(f"[tmb] no overview.md in {job_dir}; running assess first...", file=sys.stderr)
        overview, _, _ = assess.run(args.path, skill, job_dir, model=args.model, verbose=True)
    print(f"[tmb] plan -> {job_dir}")
    try:
        plan_obj, usage = plan_mod.run(args.path, skill, job_dir, overview,
                                       model=args.model, verbose=True)
    except LLMError as e:
        print(f"LLM error: {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"plan parse error: {e}", file=sys.stderr)
        return 1
    n_items = len(plan_obj.get("items", []))
    n_risks = len(plan_obj.get("risks", []))
    print(f"[tmb] done. plan.json ({n_items} items, {n_risks} risks) + plan.md + test-plan.md. job: {job_dir}")
    return 0


def _resolve_plan_and_skill(args):
    if args.plan:
        p = Path(args.plan)
        if not p.exists():
            print(f"plan file not found: {p}", file=sys.stderr)
            return None, None, None
        plan_obj = json.loads(p.read_text())
        job_dir = p.parent
        skill = _load_skill(plan_obj.get("recipe", ""))
        if not skill:
            return None, None, None
        return skill, plan_obj, job_dir
    # else use --job
    job_dir = Path(fsutil.OUT_DIR) / args.job if args.job else fsutil.latest_job()
    if not job_dir or not (Path(job_dir) / "plan.json").exists():
        print(f"no plan.json found (job={args.job or 'latest'}). Run `tmb plan` first.", file=sys.stderr)
        return None, None, None
    job_dir = Path(job_dir)
    plan_obj = json.loads((job_dir / "plan.json").read_text())
    skill = _load_skill(plan_obj.get("recipe", ""))
    if not skill:
        return None, None, None
    return skill, plan_obj, job_dir


def _confirm_apply(args):
    if not args.apply:
        return True
    if args.yes:
        return True
    try:
        ans = input("Apply transformed files back to source? [y/N] ")
    except EOFError:
        ans = ""
    if ans.strip().lower() not in ("y", "yes"):
        print("[tmb] apply declined; results left in out/. Use --apply --yes to skip this prompt.")
        return False
    return True


def _resolve_job(job_arg, need="transform.json"):
    """Resolve a job dir from --job: accept a full path (containing `need`) or a
    timestamp under the default .tmb/out/."""
    if job_arg:
        candidate = Path(job_arg)
        if (candidate / need).exists():
            return candidate
        candidate = Path(fsutil.OUT_DIR) / job_arg
        if (candidate / need).exists():
            return candidate
    j = fsutil.latest_job()
    if j and (j / need).exists():
        return j
    return None


def cmd_transform(args):
    skill, plan_obj, job_dir = _resolve_plan_and_skill(args)
    if not skill:
        return 1
    if not _confirm_apply(args):
        args.apply = False
    print(f"[tmb] transform (skill={skill['id']}) -> {job_dir}"
          + ("  [agent]" if args.agent else ""))
    try:
        state = transform.run(args.path, skill, job_dir, plan_obj,
                              apply=args.apply, heal_rounds=args.heal_rounds,
                              build_cmd=args.build, test_cmd=args.test,
                              model=args.model, verbose=True,
                              agent=args.agent, max_steps=args.max_steps,
                              jobs=args.jobs,
                              mem_threshold=args.mem_threshold, mem_keep=args.mem_keep)
    except LLMError as e:
        print(f"LLM error: {e}", file=sys.stderr)
        return 1
    v = state.get("verify", {})
    print(f"[tmb] done. out/: {job_dir}/out  verify={'PASS' if v.get('ok') else 'FAIL'}"
          f"  applied={state.get('applied', False)}")
    if not v.get("ok") and not v.get("skipped"):
        print(f"[tmb] verification gate FAILED — review {job_dir}/transform.json", file=sys.stderr)
    return 0 if v.get("ok") else 2


def cmd_run(args):
    skill = _load_skill(args.recipe)
    if not skill:
        return 1
    if not _confirm_apply(args):
        args.apply = False
    job_dir = Path(args.out) if args.out else fsutil.new_job_dir()
    job_dir.mkdir(parents=True, exist_ok=True)
    print(f"[tmb] run (skill={skill['id']}) -> {job_dir}"
          + ("  [agent]" if args.agent else ""))
    try:
        overview, _, _ = assess.run(args.path, skill, job_dir, model=args.model, verbose=True)
        plan_obj, _ = plan_mod.run(args.path, skill, job_dir, overview, model=args.model, verbose=True)
        state = transform.run(args.path, skill, job_dir, plan_obj,
                              apply=args.apply, heal_rounds=args.heal_rounds,
                              build_cmd=args.build, test_cmd=args.test,
                              model=args.model, verbose=True,
                              agent=args.agent, max_steps=args.max_steps,
                              jobs=args.jobs,
                              mem_threshold=args.mem_threshold, mem_keep=args.mem_keep)
        report.run(job_dir, model=args.model, verbose=True)
    except LLMError as e:
        print(f"LLM error: {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"plan parse error: {e}", file=sys.stderr)
        return 1
    v = state.get("verify", {})
    print(f"\n[tmb] complete. deliverables in {job_dir}:")
    print(f"  overview.md  plan.json + plan.md  test-plan.md  transform.json  report.md  out/")
    print(f"  verify={'PASS' if v.get('ok') else 'FAIL'}  applied={state.get('applied', False)}")
    return 0 if v.get("ok") else 2


def cmd_resume(args):
    """Resume an agentic fix loop from a saved transcript."""
    from .agent import Agent
    from .tools import Tools
    from .prompts import system_prompt
    from .transform import _AGENT_ADDENDUM
    job_dir = _resolve_job(args.job, need="transform.json")
    if not job_dir:
        print(f"no job found (job={args.job or 'latest'}).", file=sys.stderr)
        return 1
    state = json.loads((job_dir / "transform.json").read_text())
    plan_obj = json.loads((job_dir / "plan.json").read_text())
    skill = _load_skill(plan_obj.get("recipe", ""))
    if not skill:
        return 1
    transcript = job_dir / "agent_transcript.json"
    if not transcript.exists():
        print(f"no agent_transcript.json in {job_dir} (was --agent used?).", file=sys.stderr)
        return 1
    out_root = Path(state["out_root"])
    src_root = Path(state["src_root"])
    tools = Tools(out_root, src_root, plan_obj, skill, verbose=True)
    agent = Agent(tools, model=args.model, max_steps=args.max_steps,
                  verbose=True, transcript_path=transcript,
                  mem_threshold=args.mem_threshold, mem_keep=args.mem_keep)
    agent.messages = Agent.load_transcript(transcript)
    summary, usage, hit_max = agent.run("", "", resume=True)
    print(f"[tmb] resume: {'max-steps' if hit_max else 'done'} after {agent.steps} more steps")
    print(f"[tmb] summary: {summary[:500]}")
    # re-run the authoritative verify gate and update state
    from .transform import _run_verify
    verify = _run_verify(skill, out_root, verbose=True)
    state["verify"] = verify
    state.setdefault("agent", {})["summary"] = (summary or "")[:2000]
    state["agent"]["hit_max"] = hit_max
    state["agent"]["steps"] = agent.steps
    (job_dir / "transform.json").write_text(json.dumps(state, indent=2, ensure_ascii=False))
    print(f"[tmb] verify={'PASS' if verify.get('ok') else 'FAIL'}")
    return 0 if verify.get("ok") else 2


def cmd_report(args):
    job_dir = _resolve_job(args.job, need="plan.json")
    if not job_dir:
        print(f"no job found (job={args.job or 'latest'}).", file=sys.stderr)
        return 1
    if not (job_dir / "transform.json").exists():
        print(f"no transform.json in {job_dir}. Run `tmb transform` first.", file=sys.stderr)
        return 1
    try:
        report.run(job_dir, model=args.model, verbose=True)
    except LLMError as e:
        print(f"LLM error: {e}", file=sys.stderr)
        return 1
    print(f"[tmb] report -> {job_dir}/report.md")
    return 0


def cmd_restore(args):
    job_dir = _resolve_job(args.job, need="transform.json")
    if not job_dir:
        print(f"no transform.json in job {args.job or 'latest'}.", file=sys.stderr)
        return 1
    state = json.loads((job_dir / "transform.json").read_text())
    backup = state.get("backup")
    if not backup or not Path(backup).exists():
        print(f"no backup recorded for this job (was --apply used?).", file=sys.stderr)
        return 1
    src_root = state.get("src_root", ".")
    print(f"[tmb] restoring {src_root} from backup {backup}")
    # restore by re-mirroring backup -> src (overwrites)
    import shutil
    for dp, dn, fn in os.walk(backup):
        rel = os.path.relpath(dp, backup)
        tgt = Path(src_root) / rel if rel != "." else Path(src_root)
        tgt.mkdir(parents=True, exist_ok=True)
        for f in fn:
            try:
                shutil.copy2(os.path.join(dp, f), tgt / f)
            except Exception:
                pass
    print("[tmb] restore complete.")
    return 0


# ---------- argparse ----------

def build_parser():
    p = argparse.ArgumentParser(prog="tmb",
        description="Migrate application code and SQL/stored procedures onto Tencent Cloud.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("models", help="list gateway models").set_defaults(func=cmd_models)

    sp = sub.add_parser("skills", help="list/show skills")
    sp_sub = sp.add_subparsers(dest="skills_cmd", required=True)
    sp_sub.add_parser("list", help="list installed skills").set_defaults(func=cmd_skills_list)
    show = sp_sub.add_parser("show", help="show a skill's manifest")
    show.add_argument("skill_id")
    show.set_defaults(func=cmd_skills_show)

    cp = sub.add_parser("config", help="get/set/use config")
    cp.add_argument("action", choices=["get", "set", "use"])
    cp.add_argument("key", nargs="?", default=None)
    cp.add_argument("value", nargs="?", default=None)
    cp.set_defaults(func=cmd_config)

    def add_path_recipe(c):
        c.add_argument("path", nargs="?", default=".", help="project path (default: .)")
        c.add_argument("-r", "--recipe", required=True, help="skill id")
        c.add_argument("-o", "--out", default=None, help="output job dir (default: .tmb/out/<ts>)")
        c.add_argument("--model", default=None)

    a = sub.add_parser("assess", help="assess a codebase -> overview.md")
    add_path_recipe(a)
    a.set_defaults(func=cmd_assess)

    pl = sub.add_parser("plan", help="build plan.json + test-plan.md (runs assess if needed)")
    add_path_recipe(pl)
    pl.set_defaults(func=cmd_plan)

    def add_apply_heal(c):
        c.add_argument("--apply", action="store_true", help="write changes back to source (after backup)")
        c.add_argument("--yes", action="store_true", help="skip the --apply confirmation prompt")
        c.add_argument("--heal-rounds", type=int, default=0, help="narrow self-heal rounds (0=off)")
        c.add_argument("--agent", action="store_true",
                       help="agentic tool-use fix loop: model drives read/write/build/verify until passing")
        c.add_argument("--max-steps", type=int, default=24, help="max agent loop steps")
        c.add_argument("--jobs", type=int, default=1,
                       help="parallel workers for per-file transform (sub-agent fan-out)")
        c.add_argument("--mem-threshold", type=int, default=32000,
                       help="agent memory compression trigger (est. tokens); 0=off")
        c.add_argument("--mem-keep", type=int, default=6000,
                       help="est. tokens of recent turns to keep verbatim when compressing")
        c.add_argument("--build", default=None, help="build command for heal/agent")
        c.add_argument("--test", default=None, help="test command for heal/agent")

    tr = sub.add_parser("transform", help="apply a plan.json -> out/ (or --apply)")
    tr.add_argument("path", nargs="?", default=".", help="project path (default: .)")
    tr.add_argument("--plan", default=None, help="path to plan.json (default: latest job)")
    tr.add_argument("--job", default=None, help="job timestamp to use (default: latest)")
    tr.add_argument("-o", "--out", default=None, help="output job dir")
    tr.add_argument("--model", default=None)
    add_apply_heal(tr)
    tr.set_defaults(func=cmd_transform)

    rn = sub.add_parser("run", help="assess + plan + transform + report in one shot")
    add_path_recipe(rn)
    add_apply_heal(rn)
    rn.set_defaults(func=cmd_run)

    rp = sub.add_parser("report", help="(re)generate execution report for a job")
    rp.add_argument("--job", default=None, help="job timestamp (default: latest)")
    rp.add_argument("--model", default=None)
    rp.set_defaults(func=cmd_report)

    rs = sub.add_parser("restore", help="restore source from a job's backup (--apply jobs only)")
    rs.add_argument("--job", default=None, help="job timestamp (default: latest)")
    rs.set_defaults(func=cmd_restore)

    rsm = sub.add_parser("resume", help="resume an agentic fix loop from its saved transcript")
    rsm.add_argument("--job", default=None, help="job timestamp (default: latest)")
    rsm.add_argument("--max-steps", type=int, default=24, help="max additional agent steps")
    rsm.add_argument("--mem-threshold", type=int, default=32000, help="memory compression trigger (0=off)")
    rsm.add_argument("--mem-keep", type=int, default=6000, help="tokens of recent turns kept when compressing")
    rsm.add_argument("--model", default=None)
    rsm.set_defaults(func=cmd_resume)

    return p


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 1
    return args.func(args)