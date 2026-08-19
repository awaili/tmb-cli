# tmb Prompt Templates

Prompts that drive the `tmb` CLI, which calls Ollama-gateway cloud models to **migrate application code and SQL/stored procedures onto Tencent Cloud**.

## Tool scope

- **SQL / stored procedures**: Oracle PL/SQL, SQL Server T-SQL, MySQL → TencentDB targets — TDSQL for PostgreSQL (formerly TBase) in Oracle-compatibility mode or PostgreSQL mode, TDSQL-C PostgreSQL, TencentDB for MySQL / TDSQL for MySQL. Converts procedures, functions, triggers, packages.
- **Application code**: Java / Python / C++ / Go / JavaScript (Node.js) / C# (.NET) / PHP / Ruby — replace AWS / Azure / GCP / Alibaba Cloud SDK calls with **Tencent Cloud SDK** calls and retarget database connections to TencentDB. Kotlin & Scala (JVM) migrate via the Java guide.
- Recipe catalog: each recipe is a skill in `../skills/` (see `../skills/README.md`).

## Composition

A single model call = **system prompt** + **phase prompt**, where the phase prompt has **domain guides** and **factual data** substituted into it:

```
system  = 00-system.md
user    = one of 01–06, with {{DOMAIN_GUIDE}} / {{FACTS}} / {{...}} replaced by real content
```

## Placeholder convention

- Placeholders use `{{NAME}}` (double braces).
- The CLI fills them by **string replacement**, never `str.format` — so literal `{` and `}` inside prompt bodies (C++/SQL/JSON examples) are preserved verbatim and never collide.
- Required placeholders are listed in each file's "Placeholders" section.

## File inventory

| File | Phase | Output | Output format |
|---|---|---|---|
| 00-system.md | global | persona and hard rules | — |
| 01-assess.md | Assess | overview.md (with blue/green/red compatibility grading) | Markdown |
| 02-plan.md | Plan | plan.json | JSON only |
| 03-testplan.md | Plan | test-plan.md | Markdown |
| 04-transform.md | Transform | rewritten single file/object (existing source file) | file content only |
| 04b-create.md | Transform | a net-new file generated from its `change` spec (Dockerfile / compose / k8s manifest / extracted service module / contract / shared lib / ConfigMap) | file content only |
| 05-heal.md | self-heal | repaired full file | file content only |
| 06-summary.md | Report | execution report (with blue/green/red counts) | Markdown |

`plan.md` (human-readable) is **rendered locally by the CLI from `plan.json`**, never by the LLM, to avoid format drift.

## Domain guides

`domains/{sql,java,python,cpp,go,javascript,csharp,php,ruby}.md` (top-level `../domains/`) — each contains: target, source→target mapping tables, Tencent Cloud SDK usage references, dependency/build changes, build/test commands, API-stability constraints, red-flag items. Injected into `{{DOMAIN_GUIDE}}` of plan/transform/testplan/heal. SQL is the primary domain; Kotlin/Scala (JVM) use the Java guide.

Two **cross-cutting base guides** — `domains/container.md` (containerize onto TKE) and `domains/microservice.md` (decompose a monolith) — are injected **always** (skill frontmatter `base_guide`), regardless of file language, for the `containerize-tencent` and `monolith-to-microservices` skills.

## Skills (recipe units)

The runnable invocation unit is a **skill** at `../skills/<id>/SKILL.md` — a thin manifest whose `domain_guide` frontmatter selects one of the domain guides above (and an optional `base_guide` always injected for cross-cutting skills). The CLI loads a skill, injects its domain guide(s) (per-file language for code skills), and runs these engine prompts through the Assess → Plan → Transform → Heal → Report pipeline. Skills never duplicate engine or domain content. See `../skills/README.md` and `../README.md`.

## Blue / Green / Red grading (shared by assess/plan/summary; mirrors Tencent's migration-tool report)

- 🔵 **Blue (fully compatible)**: runs as-is; no change required.
- 🟢 **Green (auto-convertible)**: tmb can convert automatically; listed in plan `items[]` (existing source files) or `creates[]` (net-new files for additive/structural skills like containerize/microservice).
- 🔴 **Red (incompatible / manual)**: cannot be safely auto-converted; listed in plan `risks[]`; during transform the original is preserved verbatim and marked `tmb-uncertain`.

## Output discipline (all phases)

- "file content only": no ``` fences, no commentary, no diff markers.
- "JSON only": no fences, no surrounding prose; must be a single `json.loads`-parseable object/array.
- "Markdown": emit only the requested sections; add no extra top-level title.
- Behavior-preserving: change only what the recipe requires; never refactor unrelated code, remove existing functionality, or invent non-existent imports / SDKs / database functions.
- Red items are always preserved + marked `tmb-uncertain`; never force-converted.