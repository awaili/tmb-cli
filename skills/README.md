# tmb skills

Each subdirectory is one migration skill, structured to match the standard Claude Code skill format. The `tmb` CLI discovers skills by reading each `SKILL.md`'s YAML frontmatter.

## Standard skill structure

```
skill-name/
├── SKILL.md                 # required: frontmatter (name, description, version, recipe metadata) + lean imperative body
├── references/
│   └── details.md           # target specifics, blue/green/red grading, build & test, red-flag items
├── scripts/
│   └── verify.py            # deterministic verification runner (static lint / parse / compile / residual-SDK scan)
└── assets/
    └── plan.example.json    # a concrete example plan.json for this recipe
```

- **SKILL.md** — frontmatter (`name`, `description` in third person with trigger phrases, `version`, plus recipe metadata: `recipe`, `target`, `domain_guide`, `scope`, `intensity`, `languages`) and a lean imperative body that references the bundled resources and the shared engine/knowledge.
- **references/** — detail docs loaded as needed; keeps SKILL.md lean. `details.md` holds the recipe-specific grading and red-flag tables; the full mapping tables live in `../domains/<x>.md` (referenced, not duplicated).
- **scripts/** — deterministic, runnable code. `verify.py` per skill type:
  - SQL skills: `sqlfluff --dialect <d>` + `pglast` parse + optional `psql -f` trial-compile against `TMB_TARGET_DSN`.
  - `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent`: residual source-SDK hard-gate scanner (target: 0 hits).
  - `onprem-to-tencent`: self-hosted-endpoint + Tencent-config scanner.
  - `containerize-tencent`: stdlib structural gate (Dockerfile present; k8s `Deployment`+`Service`; image → TCR; no literal secrets).
  - `monolith-to-microservices`: stdlib structural gate (>=2 self-contained services; no in-process import across a service boundary).
  - `lang-modernize`: per-language build runner.
- **assets/** — output templates. `plan.example.json` is a concrete, validated example plan for the recipe.

Run a verify script: `python3 <skill>/scripts/verify.py <output-dir>` (exit non-zero on failure).

## Catalog

### SQL / stored procedures (`domain_guide: domains/sql.md`)
| skill | source → target | intensity |
|---|---|---|
| `oracle-to-tdsql-pg-ora` | Oracle PL/SQL → TDSQL PG (Oracle-compat mode) | light |
| `oracle-to-tdsql-pg-pure` | Oracle PL/SQL → TDSQL PG / community PG (PG mode) | heavy |
| `oracle-to-tdsql-c` | Oracle PL/SQL → TDSQL-C PostgreSQL | heavy |
| `sqlserver-to-tdsql-pg` | SQL Server T-SQL → TDSQL PG | medium |
| `mysql-to-tdsql-pg` | MySQL → TDSQL PG | medium |
| `mysql-to-tencentdb-mysql` | MySQL → TencentDB for MySQL / TDSQL for MySQL | light |
| `sql-modernize-tencent` | within-dialect modernization on TencentDB | medium |

### Application code — source cloud → Tencent Cloud (`domain_guide: domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md`, per-file language)
| skill | source → target |
|---|---|
| `aws-sdk-to-tencent` | AWS SDK → Tencent Cloud SDK + TencentDB |
| `azure-sdk-to-tencent` | Azure SDK → Tencent Cloud SDK + TencentDB |
| `gcp-sdk-to-tencent` | GCP SDK → Tencent Cloud SDK + TencentDB |
| `aliyun-sdk-to-tencent` | Alibaba Cloud SDK → Tencent Cloud SDK + TencentDB |

### Application code — re-platform
| skill | source → target |
|---|---|
| `onprem-to-tencent` | self-hosted middleware → Tencent Cloud managed services |

### Packaging & architecture (additive / structural — uses `creates[]`)
| skill | what it does |
|---|---|
| `containerize-tencent` | wrap an app (or each service) into a container + Tencent TKE manifests (Deployment/Service/ConfigMap/Secret/Ingress) with TCR images; 12-factor config externalization. Additive — emits net-new Dockerfile/compose/k8s files via `creates[]`; no business-logic rewrite. Pair with `monolith-to-microservices` when also splitting. |
| `monolith-to-microservices` | decompose a monolith into 2–N services along bounded contexts: extract per-service build+entrypoint, replace in-process cross-boundary calls with HTTP/gRPC/CKafka, define contracts, assign data ownership. Heavy, structural — `services[]` map + `creates[]` (service modules, contracts, shared lib) + `items[]` (call-site rewrites). |

### Incidental (not a cloud migration)
| skill | what it does |
|---|---|
| `lang-modernize` | language-version upgrade only (Java/Python/C++/Go/JS/C#/PHP/Ruby; Kotlin/Scala via Java); pair with a cloud skill when also migrating |

## Frontmatter schema

```yaml
---
name: <skill-id>            # = directory name
description: <third-person, with specific trigger phrases>
version: 0.1.0
recipe: <recipe-id>
target: <Tencent Cloud target>
base_guide: <optional, single domain guide always injected (cross-cutting skills: containerize-tencent -> domains/container.md, monolith-to-microservices -> domains/microservice.md)>
domain_guide: domains/sql.md | [domains/java.md, domains/python.md, domains/cpp.md, domains/go.md, domains/javascript.md, domains/csharp.md, domains/php.md, domains/ruby.md]
scope: [object, application] | [application]
intensity: light | medium | heavy
languages: [sql] | [java, python, cpp, go, javascript, csharp, php, ruby]
---
```

## Adding a skill

`mkdir -p skills/<new-id>/{references,scripts,assets}` and add `SKILL.md` + `references/details.md` + `scripts/verify.py` + `assets/plan.example.json`. The CLI picks it up automatically — no code change needed.

## Portability & maintenance

- **Repo-relative, not standalone-portable.** Two path conventions, do not mix them: the frontmatter `domain_guide` / `base_guide` are **repo-relative** (e.g. `domains/sql.md`) — the CLI resolves them as `<repo>/<path>`, so never prefix them with `../../` (that resolves outside the repo and the guide silently fails to load). The SKILL.md **body** prose references shared knowledge via `../../domains/<x>.md` and `../../prompts/` (relative to the skill file, for human readers). This is DRY and works because skills live under `tmb-cli/skills/` with `domains/` and `prompts/` as siblings. A skill copied elsewhere alone (e.g. into `.claude/skills/`) would not resolve those paths — the `tmb` CLI resolves them at runtime. If true standalone portability is ever needed, copy the relevant domain-guide excerpt into the skill's `references/`.
- **Generated vs hand-written.** 11 of 15 skills are generated by `../tools/gen_skills.py` (AWS/Azure/GCP/Alibaba, onprem, lang-modernize, and the 5 non-ora/pure SQL skills). Edit those via the generator and re-run, not by hand. `oracle-to-tdsql-pg-ora`, `oracle-to-tdsql-pg-pure`, `containerize-tencent`, and `monolith-to-microservices` are hand-written (the canonical Oracle examples and the additive/structural `creates[]` skills).
- **Verify scripts.** Each skill bundles its own `scripts/verify.py` (standard self-contained skill model). The 4 source-cloud skills share an identical residual-SDK scanner (differing only by docstring) and the 7 SQL skills share a verifier differing only by `DIALECT`/`PG_PARSE` constants — intentional per-skill bundling over a shared lib, trading a little duplication for portability of each skill's verification.