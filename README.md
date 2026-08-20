# tmb — Tencent Cloud migration CLI

A local CLI that calls an LLM to migrate **application code (Java / Python / C++ / Go / JavaScript / C# / PHP / Ruby)** and **SQL / stored procedures** onto **Tencent Cloud**: code → Tencent Cloud SDK + TencentDB, SQL → TDSQL for PostgreSQL (formerly TBase) / TDSQL-C / TencentDB for MySQL. Kotlin & Scala (JVM) migrate via the Java guide.

It also handles **packaging & architecture**: `containerize-tencent` wraps an app (or each service) into a container + Tencent **TKE** manifests with **TCR** images (12-factor config externalization), and `monolith-to-microservices` decomposes a monolith into bounded-context services (HTTP/gRPC/CKafka between them, per-service data, API contracts). These are **additive** — they emit net-new `Dockerfile`/`docker-compose`/`k8s/*.yaml` and extracted service modules via the plan's `creates[]`.

The engine speaks the OpenAI Chat Completions protocol (`/v1/chat/completions` + `Authorization: Bearer`), so it works against **any OpenAI-compatible gateway**. Two backends ship as presets:

- **Tencent Cloud TokenHub** (`tmb config use tokenhub`) — Tencent's official OpenAI-compatible LLM platform (混元 / DeepSeek / Kimi / GLM / Qwen / MiniMax). Zero local setup; just an API Key. The recommended backend for most users.
- **Local Ollama-gateway** (`tmb config use local`) — default; front-ends cloud models on this box.

## Architecture

```
tmb-cli/
  prompts/      # shared engine — phase prompts (00–06, +04b-create) + system prompt
  domains/      # shared knowledge — source→target mapping tables (sql/java/python/cpp/go/javascript/csharp/php/ruby) + cross-cutting base guides (container.md, microservice.md)
  skills/       # recipe skills — one SKILL.md per migration recipe (the invocation unit)
  tools/        # build tooling — gen_skills.py generates 11 of the 15 skills
  tmb/          # CLI code (engine: LLM client, phase orchestration, skill loader, inventory)
```

Three layers, no duplication:
- **Engine** (`prompts/00–06`): the Assess → Plan → Transform → Heal → Report pipeline. Shared by every skill.
- **Knowledge** (`domains/`): the mapping tables and Tencent Cloud SDK usage references. Referenced by skills via `domain_guide`.
- **Skills** (`skills/<id>/SKILL.md`): thin recipe manifests (target, intensity, scope, red-flag summary). The unit a user invokes.

## How a run composes

```
system  = prompts/00-system.md
user    = prompts/0N-<phase>.md   with {{DOMAIN_GUIDE}} ← domains/<x>.md (from the skill)
                                       {{FACTS}} ← local inventory / file content
                                       {{CHANGE_SPEC}} ← plan.json
```

The CLI loads the skill's `domain_guide` frontmatter (plus an optional `base_guide` always injected for cross-cutting skills), injects the matching domain guide(s) per file language, and drives the four-phase loop producing the three deliverables (`overview.md`, `plan.json`+`plan.md`, `test-plan.md`) plus an execution `report.md` under `.tmb/out/<job>/`. `plan.json` carries `build_changes` (deps/config/provision), `items` (per-file rewrites of **existing** source files), `creates` (net-new files for additive/structural skills), `risks`, and (for decomposition) `services`.

## Blue / Green / Red grading

Mirrors Tencent's migration-tool compatibility report:
- 🔵 Blue: fully compatible; no change.
- 🟢 Green: auto-converted by tmb.
- 🔴 Red: manual; preserved verbatim + `tmb-uncertain`; never force-converted.

## Install

Zero external dependencies (Python 3.8+ stdlib only). Either run in place:

```
./bin/tmb --help
python3 -m tmb --help
```

or install:

```
pip install -e .
tmb --help
```

Config lives in `~/.tmb/config.json`; env overrides `TMB_ENDPOINT`, `TMB_MODEL`, `TMB_API_KEY`.
Default backend: local Ollama-gateway `http://127.0.0.1:11434/v1`, model `glm-5.2:cloud`.

### LLM backend — Tencent Cloud TokenHub (recommended)

TokenHub is Tencent Cloud's OpenAI-compatible LLM platform — same `/v1/chat/completions` +
`Bearer` auth as the local gateway, so the engine needs no code change. Get an API Key at
<https://console.cloud.tencent.com/tokenhub/apikey>, then:

```
tmb config use tokenhub              # Guangzhou (CN mainland)
# or:  tmb config use tokenhub-intl  # Singapore (global)
tmb config set api_key <your-TokenHub-API-Key>
tmb models                           # lists available model ids
```

`use` only switches `endpoint` + `model` and **preserves your `api_key`**, so you can flip
between `local` and `tokenhub` without re-entering credentials. Available model ids on
TokenHub (short ids, no `:cloud` suffix): `glm-5.3`, `deepseek-v4-pro`, `deepseek-v4-flash`,
`kimi-k3`, `qwen3.5-plus`, `minimax-m3`, `hy3` — set with `tmb config set model <id>`.

> `--agent` mode uses OpenAI tool-calling, which TokenHub supports at the protocol level but
> **varies by model** (some models ignore `tools`). For the agentic fix loop prefer
> `deepseek-v4-pro` / `kimi-k3` / `qwen3.5-plus` / `glm-5.3`; plain `tmb run` (non-agent)
> works with any model. The engine calls non-streaming (`stream: false`), so TokenHub's
> mid-stream SSE error frames don't affect it.

## CLI surface

```
tmb models                              list gateway models
tmb skills list                         list installed skills (from skills/*/SKILL.md)
tmb skills show <id>                    show a skill's manifest
tmb assess  [PATH] -r <skill> [-o DIR]  produce overview.md
tmb plan    [PATH] -r <skill> [-o DIR]  produce plan.json + plan.md + test-plan.md (runs assess if needed)
tmb transform [PATH] [--plan F|--job TS] [--apply] [--heal-rounds N] [--build CMD] [--test CMD]
                                        apply plan.json -> out/ (or --apply to source)
tmb run     [PATH] -r <skill> [flags]   assess + plan + transform + report in one shot
tmb resume  [--job TS] [--max-steps N]  resume an agentic fix loop from its saved transcript
tmb report  [--job TS]                  (re)generate execution report
tmb restore [--job TS]                  restore source from a job's backup (--apply jobs only)
tmb config  get|set|use <k> <v>         endpoint / model / api_key; `use <preset>` switches backend (local | tokenhub | tokenhub-intl)
```

`-r/--recipe` accepts a skill id (e.g. `oracle-to-tdsql-pg-ora`, `aws-sdk-to-tencent`,
`containerize-tencent`, `monolith-to-microservices`). `transform`/`run` flags:
`--apply` (write back to source, prompts unless `--yes`), `--yes` (skip that prompt),
`--model` (override the gateway model for this run), `--heal-rounds N` (narrow self-heal),
`--agent` (tool-use agentic fix loop), `--max-steps N`, `--build CMD`, `--test CMD`,
`--jobs N` (per-file parallel transform), `--mem-threshold` / `--mem-keep` (agent memory
compression).

A run produces, under `.tmb/out/<job>/` (or `-o`): `overview.md`, `plan.json` + `plan.md`,
`test-plan.md`, `transform.json`, `report.md`, the migrated tree in `out/` (with net-new
`creates[]` files for additive/structural skills), and (with `--agent`) `agent_transcript.json`.

### Containerize / decompose (additive & structural recipes)

These recipes are invoked the same way, but their output differs: `out/` holds **net-new
files** (the plan's `creates[]`) alongside any rewrites of existing source files.

```
# Containerize a service + emit TKE manifests (Dockerfile, docker-compose, k8s/*.yaml)
tmb run ./my-svc -r containerize-tencent
tmb plan  ./my-svc -r containerize-tencent        # just the plan; inspect creates[] first
tmb transform ./my-svc --apply --yes              # write Dockerfile + k8s/ into source

# Decompose a monolith (services[] map + per-service modules + contracts)
tmb run ./monolith -r monolith-to-microservices

# Pair them: split first, then containerize each extracted service
tmb run ./monolith -r monolith-to-microservices --apply --yes
tmb run ./monolith/services/order-svc -r containerize-tencent
```

For these recipes `--build` / `--test` validate the **new artifacts** (not mvn / sqlfluff):
`--build "docker build -t verify ."` and `--test "kubectl apply --dry-run=client -f k8s/"`.
The structural verify gate checks — containerize: `Dockerfile` present, k8s `Deployment` +
`Service`, image → TCR, no literal secrets; microservice: ≥2 self-contained services, no
in-process import across a service boundary.

## What the engine sends the LLM

Every LLM call is the shared system prompt (`prompts/00-system.md`) plus one phase user prompt
with placeholders filled. The Transform phase has two user templates:

- `04-transform.md` — rewrites an **existing** source file (`items[]`); carries `{{FILE_CONTENT}}`
  (the original) and emits the rewritten file in place.
- `04b-create.md` — generates a **net-new** file (`creates[]`, additive/structural skills); no
  `{{FILE_CONTENT}}`, emits a brand-new file from `{{CHANGE_SPEC}}`.

Per file, `{{DOMAIN_GUIDE}}` = the skill's `base_guide` (always, for cross-cutting skills) plus
the matching `domains/<lang>.md`; for a `Dockerfile` / `yaml` create (no language guide) only the
base guide is injected. `{{GLOBAL_CONVENTIONS}}` carries the skill's hard rules plus `build_changes`.

`04b-create.md` filled for a `Dockerfile` (`containerize-tencent`, `kind: containerfile`):

```
File: Dockerfile   Language: dockerfile   Kind: containerfile
CHANGE_SPEC: Multi-stage: builder FROM maven:3.9-eclipse-temurin-21 runs mvn -q -o package
  -DskipTests; runtime FROM eclipse-temurin:21-jre COPY target/*.jar; ENTRYPOINT java -jar;
  EXPOSE 8080; HEALTHCHECK /actuator/health; USER 1000
GLOBAL_CONVENTIONS: images -> TCR (ccr.ccs.tencentyun.com/<ns>/<repo>:<tag>); credentials via
  K8s Secret/env, never literal; liveness/readiness on /actuator/health; 12-factor
  (server.port -> ${PORT:8080}, DB url -> ${DB_URL}); + build_changes list
DOMAIN_GUIDE: domains/container.md (base only — no dockerfile language guide)
```

`04b-create.md` filled for an OpenAPI contract (`monolith-to-microservices`, `kind: contract`):

```
File: contracts/order-svc.openapi.yaml   Kind: contract
CHANGE_SPEC: OpenAPI 3: POST /orders, GET /orders/{id}; schemas; auth; idempotency-key header
GLOBAL_CONVENTIONS: each service self-contained (own build/entrypoint/config); no in-process
  import across service boundaries; per-service DB/schema; shared code in common-lib
DOMAIN_GUIDE: domains/microservice.md (base only)
```

By contrast, an `items[]` rewrite of an existing `OrderService.java` (in-process
`billingService.charge(...)` -> HTTP to `billing-svc /charge`) goes through `04-transform.md`,
which additionally injects `{{FILE_CONTENT}}` (the original file) so the model edits in place
rather than generating from scratch.

## Harness (agentic) mode

`tmb ... --agent` turns the fix phase into a real tool-use agent loop. The model is given
tools — `read_file`, `write_file`, `list_dir`, `grep`, `run_build`, `run_verify`, `read_plan`,
and `spawn_subagent` (`tmb/tools.py`) — and drives observe → act → observe until `run_verify`
(and `run_build`/`run_test` if configured) pass, then stops. Rules: never revert Tencent
targets back to the source SDK/dialect; for unfixable points add a `tmb-uncertain` comment
and move on. The loop is capped by `--max-steps` and its transcript is checkpointed to
`agent_transcript.json`, so `tmb resume --job <ts>` continues a paused/`max-steps`-hit run.
All four local-gateway models (qwen3.5 / kimi-k3 / deepseek-v4-pro / glm-5.2 `:cloud`) support
`tools`+`thinking`. On TokenHub, tool-calling is model-dependent — see the TokenHub note above.

### Sub-agents

- **Agentic delegation**: in `--agent` mode the model can call `spawn_subagent(task)` to
  spawn a depth-limited child agent (depth 1 — children cannot spawn further) that runs its
  own tool loop on an isolated subtask (e.g. "fix all compile errors in the persistence
  layer") and returns its summary to the parent. The child shares the same `out/` tree and
  tools. Implemented in `tmb/tools.py` + `tmb/agent.py`.
- **Pipeline fan-out**: `--jobs N` parallelizes the per-file transform across N workers
  (each an independent LLM call writing to a distinct path). Default 1 (sequential).

### Memory + compression

The agent's working memory is its message list; tool results (file contents, build logs,
grep) accumulate. Before each step, if the estimated token count exceeds `--mem-threshold`
(default 32000; `0` disables), older complete turns are LLM-summarized into one compact
"compacted memory" block; the system prompt, the original goal, and the most recent turns
(`--mem-keep` tokens) are kept verbatim. Compression works on whole turns, so
tool_call/tool_result pairs are never split (`tmb/memory.py`). Each compression is logged to
`agent_memory.json`; the live (possibly compacted) transcript is in `agent_transcript.json`,
so `tmb resume` rehydrates from the compacted state and continues.

## Safety

- Default writes to `.tmb/out/<job>/out/` (a full mirror with transforms applied; **additive skills also generate net-new `creates[]` files** there); `--apply` copies changed + created files back to source after backing up to `.tmb/backup/<ts>/`, prompting unless `--yes`. `tmb restore --job <ts>` rolls back.
- In `--agent` mode, `write_file` writes only to `out/` (never source directly); `run_build` executes the given shell command in `out/` — review the command before running untrusted builds.
- Residual source-SDK scan is a hard gate (the skill's `scripts/verify.py`): for code skills the output must contain zero `boto3`/`aws-sdk`/`oss2`/`aliyun-sdk`/`google-cloud`/`azure-sdk`/`oracle.jdbc`/`cx_Oracle`/`oracledb` references; for SQL skills it runs `sqlfluff`/`pglast`/`psql` checks. `containerize-tencent` structurally gates a Dockerfile + `Deployment`+`Service` + TCR image + no literal secrets + liveness/readiness probes; `monolith-to-microservices` gates >=2 self-contained services with no in-process import across a boundary. CLI exits 2 on gate failure.
- Red items preserved + `tmb-uncertain`; never force-converted.

## Scenarios: which recipe do I use?

Real "go-to-cloud" situations rarely match a recipe name verbatim. These worked examples show
the starting code, the decision, and the exact commands. Each "before" snippet is a real fixture
under `test/` — run the commands there to try them.

### 1. AWS Python (S3 + SQS + DynamoDB) -> Tencent Cloud

Before (`test/py-aws-multi/app.py`):
```python
import boto3
s3  = boto3.client("s3",       region_name="us-east-1")
sqs = boto3.client("sqs",      region_name="us-east-1")
dyn = boto3.client("dynamodb", region_name="us-east-1")
```
Decision: source cloud = AWS, application code -> **`aws-sdk-to-tencent`**. S3 -> COS,
SQS -> CKafka/CMQ, DynamoDB -> TencentDB. The DB is NoSQL, so no SQL-dialect migration is needed —
one recipe covers it.
```
tmb run ./py-aws-multi -r aws-sdk-to-tencent
# gate: residual boto3 = 0; build_changes drops boto3, adds tencentcloud-sdk-python + cos-sdk
```

### 2. AWS Java (S3) + Oracle DB -> Tencent Cloud  (composite — two recipes)

Before (`test/java-aws-s3/.../S3Uploader.java`):
```java
static AmazonS3 s3 = AmazonS3ClientBuilder.standard().withRegion("us-east-1").build();
Class.forName("oracle.jdbc.OracleDriver");
DriverManager.getConnection("jdbc:oracle:thin:@dbhost:1521:ORCL", "u", "p");
```
Decision: the **app-code SDK swap** (S3 -> COS, JDBC retarget) is `aws-sdk-to-tencent`; but the
**Oracle database** is a SQL migration, outside that recipe's scope. Simple embedded SQL is
converted in-app by `aws-sdk-to-tencent` (via `domains/sql.md`); **stored procedures / packages
must be migrated separately** with `oracle-to-tdsql-pg-ora` (TDSQL PG Oracle-compat mode) or
`-pure` (strict PL/pgSQL). Lesson: when the DB isn't the same dialect, split into an app pass
and a SQL pass.
```
tmb run ./java-aws-s3 -r aws-sdk-to-tencent      # app code + embedded SQL
tmb run ./db        -r oracle-to-tdsql-pg-ora    # PL/SQL packages (if any)
```

### 3. On-prem middleware Python app -> Tencent managed services

Before (`test/onprem-py-app/app.py`):
```python
DB_URL = "mysql+pymysql://app:secret@127.0.0.1:3306/orders"
r = redis.Redis(host="localhost", port=6379, db=0)
producer = KafkaProducer(bootstrap_servers="localhost:9092")
es = Elasticsearch(["http://localhost:9200"])
minio_client = Minio("localhost:9000", access_key="miniokey", secret_key="miniosecret")
celery_app = Celery("worker", broker="redis://localhost:6379/1", backend="redis://localhost:6379/2")
```
Decision: self-hosted middleware -> managed -> **`onprem-to-tencent`**. MySQL -> TencentDB for
MySQL, Redis -> TencentDB for Redis, Kafka -> CKafka, ES -> Tencent Cloud ES, MinIO -> COS, Celery
kept (broker -> Redis/CKafka). Most data-plane libs stay; connection configs retarget; MinIO -> COS
is an SDK swap.
```
tmb run ./onprem-py-app -r onprem-to-tencent
# gate: no literal self-hosted endpoint (127.0.0.1 / localhost); build_changes retarget configs
```

### 4. Oracle PL/SQL package -> TDSQL for PostgreSQL  (pick the variant)

Before (`test/sql-oracle-pkg/pkg_billing.pkb`) — a PL/SQL package body (procedures, cursors,
exceptions, possibly `UTL_FILE`).
Decision — three variants by target:
- TDSQL PG **Oracle-compatibility mode** (`SQL MODE 'oracle'`) -> **`oracle-to-tdsql-pg-ora`**
  (light: most PL/SQL stays blue/green).
- **Pure PG / community PG** -> **`oracle-to-tdsql-pg-pure`** (strict PL/pgSQL mapping; greener/redder).
- **TDSQL-C** (cloud-native PG) -> **`oracle-to-tdsql-c`**.
`UTL_FILE` file-write and other non-portable bits -> red, preserved + `tmb-uncertain`.
```
tmb run ./db -r oracle-to-tdsql-pg-ora
# gate: sqlfluff --dialect postgres + pglast parse
```

### 5. Spring Boot service on a VM -> container on TKE

Before (`test/java-springboot/.../application.yml`):
```yaml
server:
  port: 8080
spring:
  datasource:
    url: jdbc:postgresql://localhost:5432/orders
    password: changeme
```
Decision: this is **packaging**, not an SDK migration -> **`containerize-tencent`**. It emits
**brand-new** `creates[]` files (multi-stage `Dockerfile`, `k8s/deployment.yaml` + `service.yaml`,
`Secret`) and externalizes config (`build_changes`/`items`: `port -> ${PORT:8080}`,
`url -> ${DB_URL}`, `password -> ${DB_PASS}`); image -> TCR; probes hit `/actuator/health`.
```
tmb run ./java-springboot -r containerize-tencent \
  --build "docker build -t v ." --test "kubectl apply --dry-run=client -f k8s/"
# out/ gains Dockerfile + k8s/ that did not exist in source
```

### 6. Monolith -> microservices, then containerize each

Before (`test/java-monolith/.../OrderService.java`):
```java
private final BillingService billingService = new BillingService();
private final InventoryService inventoryService = new InventoryService();
public String placeOrder(String order) {
    inventoryService.check(order);
    billingService.charge(order);
    return "ok";
}
```
Decision: structural refactor -> **`monolith-to-microservices`** (split along orders/billing/
inventory bounded contexts). `creates[]`: per-service pom + entrypoint, OpenAPI contracts,
common-lib; `items[]`: `billingService.charge(...)` -> HTTP to `billing-svc /charge` (timeout/
retry/idempotency); `services[]` is the decomposition map. A cross-context `@Transactional` ->
red (saga/outbox). Then containerize each service.
```
tmb run ./java-monolith -r monolith-to-microservices --apply --yes
tmb run ./java-monolith/services/order-svc -r containerize-tencent
```

### 7. Composite: Java 8 on AWS VM -> Java 21 + Tencent SDK + TKE container

A stack needing three passes, each consuming the previous output:
1. **`lang-modernize`** — javax -> jakarta, Java 8 -> 21.
2. **`aws-sdk-to-tencent`** — AWS SDK -> Tencent Cloud SDK + TencentDB.
3. **`containerize-tencent`** — package as a container on TKE.
```
tmb run ./app -r lang-modernize        --apply --yes   # 1. language
tmb run ./app -r aws-sdk-to-tencent    --apply --yes   # 2. cloud (reads step-1 source)
tmb run ./app -r containerize-tencent  --apply --yes   # 3. package
```

### Quick recipe picker

| Your situation | Recipe |
|---|---|
| app code on AWS / Azure / GCP / Alibaba SDKs | `aws-sdk-to-tencent` / `azure-…` / `gcp-…` / `aliyun-…` |
| self-hosted MySQL / Redis / Kafka / ES / MinIO / MQ | `onprem-to-tencent` |
| Oracle / SQL Server / MySQL stored procs | `oracle-to-tdsql-pg-ora\| -pure\| -c` / `sqlserver-to-tdsql-pg` / `mysql-to-tdsql-pg\| -tencentdb-mysql` |
| same dialect, modernize SQL | `sql-modernize-tencent` |
| language version upgrade (no cloud) | `lang-modernize` |
| package as a container on TKE | `containerize-tencent` |
| split a monolith into services | `monolith-to-microservices` |

## Adding a migration capability

`mkdir skills/<new-id>/{references,scripts,assets}` + `SKILL.md` — no code change. See `skills/README.md`. Additive/structural skills (net-new output files) use `creates[]` in the plan + a `base_guide`; the engine generates each `creates[]` file via `prompts/04b-create.md`.

## Test suite

Two layers, both offline-friendly:

- **Unit suite** (`test/unit/`, 324 tests, `pytest`) — fast and deterministic, no LLM needed.
  Covers every engine module (`config`, `prompts`, `skills`, `inventory`, `fsutil`, `plan`,
  `transform`, `memory`, `agent`, `cli`) plus a threaded **fake OpenAI-compatible gateway**
  that drives the real `bin/tmb` binary through a full `run` — assess → plan → transform →
  verify → report → restore — with canned per-phase replies. Includes `test_creates.py`
  (the additive `creates[]` pipeline, `base_guide` injection, and the containerize /
  microservice verify gates). All LLM calls are mocked or scripted; the only subprocesses
  are the CLI itself and the skills' `verify.py`.
- **E2E harness** (`test/run_tests.py`) — 30 before-migration demo projects covering every
  source cloud (AWS/Azure/GCP/Alibaba) × language (Java/Python/C++/Go/JS/C#/PHP/Ruby) and every
  SQL dialect (Oracle/T-SQL/MySQL), plus on-prem re-platforming demos (`onprem-py-app`
  MySQL/Redis/Kafka/ES/Celery/MinIO, `onprem-java-kafka` → CKafka, `onprem-py-mq`
  RabbitMQ/MongoDB), and the additive/structural pair (`java-springboot` → containerize-tencent,
  `java-monolith` → monolith-to-microservices). The Go/JS/C#/PHP/Ruby demos (`*-aws-order`) are
  longer business-logic files (order pipeline: S3 receipts, SQS events, Oracle persistence,
  tiered pricing). Runs `tmb run` against the real gateway on each (concurrently) and asserts
  deliverables, plan recipe, the verify gate, and source-marker-gone / target-marker-present
  in `out/`.

```
python3 -m pytest                      # 324/324 expected; no gateway required
python3 test/run_tests.py              # 30/30 expected; set TMB_TEST_WORKERS=N to tune concurrency
```

Run results (real gateway): **28/28 passed** — every demo's `out/` is free of source SDK/dialect
markers and contains the Tencent target (COS / TDSQL-PG / PL/pgSQL / CKafka / TDMQ). Job
outputs land in `test/.jobs/` (gitignored).