# 02 — Plan phase prompt

> Output: `plan.json` (**JSON only**). `plan.md` is rendered locally by the CLI from this JSON.

## Placeholders

- `{{RECIPE}}` — recipe id (a skill in `../skills/`, e.g. `oracle-to-tdsql-pg-ora`, `aws-sdk-to-tencent`, `onprem-to-tencent`)
- `{{TARGET}}` — target description (e.g. "TDSQL PG Oracle-compatibility mode", "Tencent Cloud SDK + TDSQL PG PostgreSQL mode")
- `{{OVERVIEW}}` — overview Markdown produced by assess
- `{{FILE_LIST}}` — candidate file/object list (path / language / obj_type / lines / dialect / current cloud SDK or DB driver / scope: object|application)
- `{{DOMAIN_GUIDE}}` — domain guide
- `{{INCLUDE}}` / `{{EXCLUDE}}` — user filters (may be empty)

## Body

Produce a structured Tencent Cloud migration plan as a **single JSON object** (`json.loads`-parseable). No Markdown, no fences, no commentary — only JSON.

Recipe: {{RECIPE}}
Target: {{TARGET}}
Filters: include={{INCLUDE}} exclude={{EXCLUDE}}

Overview:
{{OVERVIEW}}

Candidate list:
```json
{{FILE_LIST}}
```

Domain guide:
{{DOMAIN_GUIDE}}

JSON schema:

```json
{
  "recipe": "oracle-to-tdsql-pg-ora",
  "target": "TDSQL PG Oracle-compatibility mode",
  "scope": ["object", "application"],
  "strategy": "One sentence: provision target DB and switch dependencies/connections first, then convert SQL/SDK calls, then add tests",
  "order": ["deps", "source", "tests"],
  "build_changes": [
    { "file": "pom.xml", "change": "remove aws-java-sdk-s3; add com.qcloud:cos_api; ojdbc → org.postgresql:postgresql", "rationale": "SDK and DB driver switch", "risk": "med" },
    { "file": "db/00_provision.sql", "change": "CREATE DATABASE target_db SQL MODE 'oracle'; (provision target DB; mode immutable after creation)", "rationale": "Oracle-compatibility mode prerequisite", "risk": "low" },
    { "file": "src/main/resources/application.yml", "change": "spring.datasource.url → jdbc:postgresql://<host>:<port>/target_db; driver-class-name → org.postgresql.Driver; hibernate.dialect → PostgreSQLDialect", "rationale": "DB connection retarget", "risk": "med" },
    { "file": ".env", "change": "add TENCENTCLOUD_SECRET_ID/TENCENTCLOUD_SECRET_KEY; COS endpoint+region ap-guangzhou", "rationale": "Tencent Cloud credentials and COS config", "risk": "low" }
  ],
  "items": [
    {
      "path": "src/main/java/com/x/S3Uploader.java",
      "language": "java",
      "obj_type": "file",
      "scope": "application",
      "level": "green",
      "change": "AmazonS3 → COSClient; putObject/getObject; region ap-guangzhou; SecretId/SecretKey",
      "rationale": "S3 → COS object-storage migration",
      "risk": "low",
      "est_lines": 18,
      "depends_on": ["pom.xml", ".env"],
      "notes": ""
    },
    {
      "path": "db/pkg_billing.pkb",
      "language": "sql",
      "obj_type": "package_body",
      "scope": "object",
      "level": "blue",
      "change": "Keep verbatim under Oracle-compatibility mode; only verify DBMS_OUTPUT behavior",
      "rationale": "TDSQL PG Oracle-compat mode supports PACKAGE/DBMS_OUTPUT",
      "risk": "low",
      "est_lines": 0,
      "depends_on": ["db/00_provision.sql"],
      "notes": "Target DB requires SQL MODE 'oracle'"
    },
    {
      "path": "src/main/resources/mapper/OrderMapper.xml",
      "language": "sql",
      "obj_type": "embedded",
      "scope": "application",
      "level": "green",
      "change": "Embedded Oracle SQL: SYSDATE→now(), NVL→COALESCE, ROWNUM→ROW_NUMBER() OVER (...)",
      "rationale": "Application-issued SQL must match target dialect",
      "risk": "med",
      "depends_on": ["src/main/resources/application.yml"],
      "notes": ""
    }
  ],
  "creates": [
    {
      "path": "Dockerfile",
      "language": "dockerfile",
      "kind": "containerfile",
      "scope": "application",
      "level": "green",
      "change": "Multi-stage Dockerfile: builder FROM maven:3.9-eclipse-temurin-21 runs mvn -q -o package -DskipTests; runtime FROM eclipse-temurin:21-jre COPY target/*.jar; ENTRYPOINT java -jar; EXPOSE 8080; HEALTHCHECK /actuator/health; USER 1000",
      "rationale": "Containerize the Spring Boot service",
      "risk": "low",
      "depends_on": ["pom.xml"],
      "notes": "base image aligned to java.version 21"
    },
    {
      "path": "k8s/deployment.yaml",
      "language": "yaml",
      "kind": "k8s-manifest",
      "scope": "application",
      "level": "green",
      "change": "TKE Deployment image ccr.ccs.tencentyun.com/<ns>/svc:1.0.0; env from Secret (DB url, SecretId, SecretKey) + literal PORT/COS_REGION; liveness/readiness on /actuator/health; resources; replicas 2",
      "rationale": "TKE deployment for the service",
      "risk": "med",
      "depends_on": ["Dockerfile"],
      "notes": ""
    }
  ],
  "services": [
    { "name": "order-svc", "source_roots": ["src/main/java/com/x/orders"], "db_owner": "orders", "contracts": ["contracts/order-svc.openapi.yaml"], "depends_on": ["billing-svc"] }
  ],
  "risks": [
    { "severity": "high", "level": "red", "scope": "object", "point": "UTL_FILE file-write in pkg_report", "min_human_step": "Use plpython3u or an external file service; tmb preserves the original and marks tmb-uncertain" }
  ],
  "heal": { "build": "psql -f db/00_provision.sql && psql -f db/_all.sql && mvn -q compile", "test": "mvn test", "rounds": 3 }
}
```

Field spec:

- `scope`: top-level array listing which scopes are in play — `object` (standalone SQL DB objects) and/or `application` (code + embedded SQL + connection config).
- `order`: phase sequence, a subset of `deps`/`source`/`tests`.
- `build_changes`: dependency / build / **target-DB provisioning** / **connection-config** changes. Covers pom.xml / build.gradle / CMakeLists.txt / requirements.txt / `CREATE DATABASE ... SQL MODE 'oracle'` / application.yml / .env / settings.py / MyBatis config. Connection retarget (JDBC URL, driver class, Hibernate dialect, credentials, region, COS endpoint) must appear here, not in `items`.
- `items[]`: per-file or per-object work. For SQL, `obj_type` is one of `procedure|function|trigger|view|package|package_body|embedded`; `embedded` is for SQL inside code (MyBatis XML, JDBC strings, Hibernate native queries, Python `cursor.execute`). `path` may be a file or `schema.obj`. Every item carries `level` (`blue`/`green`/`red`) and `scope` (`object`/`application`).
  - `blue`: the ENTIRE file/object is fully compatible — no red/unconvertible portions. `change` says "keep verbatim" or "verify only"; `est_lines` may be 0.
  - `green`: `change` is a concrete, executable edit (fully auto-convertible).
  - `red`: the **entire** file/object is unconvertible (e.g. a SQL proc built around `UTL_FILE`, or a code file that is wholly an unconvertible client with no convertible calls). Use `level: "red"`; the transform preserves it (SQL verbatim + `tmb-uncertain`; code stubs the calls + `tmb-uncertain`). Also list in `risks[]` with `min_human_step`.
  - **Code file with MIXED convertible + unconvertible source-SDK calls** (e.g. one file using S3+SQS+DynamoDB): use `level: "green"` — do NOT mark the whole file red or defer it. The `change` converts the convertible calls AND explicitly instructs stubbing/commenting-out each unconvertible source-SDK call with `tmb-uncertain` (no live source-SDK may remain in the output). List the unconvertible calls in `risks[]`. Never skip a file's convertible work because one call is red.
- `risk`: low/med/high. `depends_on`: prior item/build_change paths (execution order).
- `risks[]`: red manual items; `level` always `red`; include `scope` and `min_human_step`. (Mirrors the `level: red` entries in `items[]` — both are kept.)
- `creates[]`: **net-new files that do NOT exist in the source tree** — additive artifacts the migration generates from scratch. Each entry: `path`, `language`, `kind` (`containerfile | compose | k8s-manifest | service-module | contract | shared-lib | configmap`), `scope` (`application`), `level` (`green`; creates are always generated, never blue/red), `change` (a concrete spec of the file's contents), `rationale`, `risk`, `depends_on`, `notes`. Use for: `Dockerfile`, `docker-compose.yml`, `k8s/*.yaml` (Deployment/Service/ConfigMap/Secret/Ingress/HPA), an extracted service's own build file + entrypoint (`service-module`), an API contract (`contract` — OpenAPI/proto), a shared library (`shared-lib`), a ConfigMap. For observability, a TKE `ServiceMonitor` / Prometheus scrape `ConfigMap` may also be a `creates[]` (the scrape target's `/metrics` endpoint itself is added to the app via `items`/`build_changes`, not here). **The transform engine generates each `creates[]` file from its `change` spec + the domain guide; the file need not (usually must not) exist in source.**
- `services[]`: (decomposition recipes) one entry per declared service — `name`, `source_roots` (the monolith packages extracted into it), `db_owner` (tables it owns), `contracts` (contract file paths it exposes), `depends_on` (other services it calls). Drives the structural verify gate.
- `heal`: suggested build/test commands and heal rounds (CLI flags may override). For SQL Oracle-compat targets, `build` must provision the target DB (`SQL MODE 'oracle'`) before compiling objects.

Requirements:

- `items` covers every blue/green candidate in `FILE_LIST` that matches the recipe; red items go into `risks`, never into `items`.
- **`items[]` and `build_changes[]` are ONLY for files that ALREADY EXIST in the source tree.** The engine drops any `items[]`/`build_changes[]` entry whose path does not exist in source (it has no original to rewrite). **Net-new files MUST go in `creates[]`**, never in `items[]` or `build_changes`. This is critical for `containerize-tencent` (Dockerfile, docker-compose, k8s manifests) and `monolith-to-microservices` (per-service build files, entrypoints, contracts, shared lib) — putting those in `items[]` silently drops them and produces an empty result.
- `change` must be concrete and executable ("replace call A with B's C method", or for `creates[]`: the full content spec), never "migrate this file".
- Apply the domain-guide mappings. Under TDSQL PG Oracle-compatibility mode, prefer `blue` for code that can remain verbatim — do not over-rewrite.
- Dependency / driver / **target-DB provisioning** / **connection-config** switches must appear in `build_changes`, not `items`. **Observability config switches** (enable a `/metrics` endpoint, set a structured-JSON stdout logger, add an OTel exporter endpoint) also go in `build_changes` (config files that already exist) — the endpoint code itself is an `items[]` rewrite on the source file.
- Embedded SQL in application code is converted using `domains/sql.md` mappings but executed as part of the application-scope transform; list these items with `obj_type: "embedded"`.
- For `containerize-tencent`: emit a `creates[]` entry for the `Dockerfile` (multi-stage per `domains/container.md`), `docker-compose.yml`, and k8s `Deployment`+`Service` (+ ConfigMap/Secret/Ingress/HPA as needed). Images → TCR (`ccr.ccs.tencentyun.com`); credentials via Secret/env (never literal); probes on the framework health endpoint — add a `startupProbe` for slow-starting apps; add `lifecycle.preStop` + `terminationGracePeriodSeconds` for graceful shutdown. Put 12-factor config externalization (existing `application.yml`/`.env`) in `build_changes`/`items`. **Stateless & lifecycle rewrites** on existing source (in-process session → Redis, local file upload → COS, in-memory cache → Redis, process-local lock → distributed lock, in-process scheduler under `replicas: N` → ShedLock/leader/TKE CronJob, daemon → foreground, graceful-shutdown config) are `items[]`/`build_changes` per `domains/container.md` "Stateless & lifecycle". **Observability** (structured stdout logs, `/metrics`, OpenTelemetry traces) is `items[]` on the app + `build_changes` for config; a scrape `ServiceMonitor`/`ConfigMap` may be `creates[]`. Add one `services[]` entry per containerized service.
- For `monolith-to-microservices`: emit `services[]` (the decomposition map) and `creates[]` for each extracted service's build file (`kind: service-module`) + entrypoint, each contract (`kind: contract`), and a shared lib (`kind: shared-lib`) if shared code is extracted. Put the cross-boundary call-site rewrites (in-process call → HTTP/gRPC/CKafka, with timeout/retry/idempotency) in `items[]` (those source files exist). Shared mutable DB / distributed transaction / chatty graph → `risks[]` (preserve + `tmb-uncertain`). Default to 2–4 services. **Each extracted service inherits the container rules** — per-service statelessness (session/cache/lock/uploads/scheduler → Redis/COS/distributed-lock/ShedLock-or-TKE-CronJob) and observability (stdout logs + `/metrics` + OpenTelemetry trace_id propagated across the new service boundary) are `items[]`/`build_changes` per `domains/container.md`; flag any scheduler left under a multi-replica service.

Output: JSON only.