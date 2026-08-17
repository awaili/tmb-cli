# 01 — Assess phase prompt

> Output: `overview.md` (Markdown, with blue/green/red compatibility grading split into object compatibility and application compatibility, mirroring Tencent's two compatibility reports). Factual inventory comes from local scanning; the LLM only grades and advises.

## Placeholders

- `{{PROJECT_PATH}}` — project root (display only)
- `{{RECIPE}}` — recipe under assessment (determines target: which TencentDB / Tencent Cloud SDK)
- `{{INVENTORY}}` — local inventory JSON: language mix, file counts, LOC, build system, current cloud SDKs, DB drivers, on-prem middleware clients, connection endpoints/regions, source SQL dialect, language versions
- `{{MANIFESTS}}` — key manifest excerpts (pom.xml / requirements.txt / CMakeLists.txt / .sql file list / application.yml / .env, truncated)
- `{{LEGACY_MARKERS}}` — detected markers grouped into (a) DB-object markers in .sql files (DBMS_*, UTL_*, @var, DELIMITER, PACKAGE, etc.) and (b) application markers in code (AWS/Alibaba SDK imports, Oracle JDBC, embedded SQL in MyBatis XML/JDBC strings/Hibernate/Python cursor.execute), with file:line examples
- `{{DOMAIN_GUIDE}}` — domain guide(s) for the current target (may be concatenated)

## Body

Using the local inventory below, produce an "overview" report (Markdown, using the section titles given; add no top-level title). The inventory is produced by a local script and is authoritative; your job is to summarize the profile, grade compatibility blue/green/red, and recommend Tencent Cloud migration paths and risks. Do not invent files or figures not present in the inventory.

Recipe (target): {{RECIPE}}
Project path: {{PROJECT_PATH}}

Inventory:
```json
{{INVENTORY}}
```

Key manifest excerpts:
```
{{MANIFESTS}}
```

Detected source markers (examples):
```
{{LEGACY_MARKERS}}
```

Domain guide:
{{DOMAIN_GUIDE}}

Emit these sections (level-1 `##`):

## Project snapshot
- Directory scale; language mix (Java/Python/C++/Go/JS/C#/PHP/Ruby/SQL file counts and LOC each; Kotlin/Scala counted under Java); build system; current cloud SDKs and DB drivers (AWS/Alibaba/Oracle/MySQL/...); on-prem middleware clients (self-hosted Kafka/Redis/MySQL/ES/...); connection endpoints/regions; source SQL dialect; language versions.

## Compatibility grading (blue/green/red)
Produce two subsections, mirroring Tencent's object-compatibility and application-compatibility reports:

### Object compatibility (standalone SQL DB objects)
- Grade the DB-object markers found in `.sql`/`.pks`/`.pkb`/`.trg`/`.vw` files:
  - 🔵 Blue: fully compatible with the TencentDB target; no change (e.g. PL/SQL kept verbatim under TDSQL PG Oracle-compatibility mode; same-dialect MySQL→TencentDB for MySQL items).
  - 🟢 Green: auto-convertible (e.g. `NVL`→`COALESCE`, `DECODE`→`CASE`, `GETDATE()`→`now()`, `ISNULL`→`COALESCE`).
  - 🔴 Red: manual (e.g. `UTL_FILE`/`UTL_HTTP`, `PRAGMA AUTONOMOUS_TRANSACTION`, DBLINK to non-Oracle, bitmap indexes).
- Give 1–2 typical examples per color (file:line). Write "none" if no SQL objects.

### Application compatibility (code + SQL issued by the app)
- Grade the application markers: cloud-SDK calls, DB drivers/connection config, and SQL embedded in code (MyBatis XML, Hibernate native queries/HQL, raw JDBC strings, Spring JdbcTemplate, Python `cursor.execute`/SQLAlchemy `text()`):
  - 🔵 Blue: runs as-is (e.g. MySQL JDBC → TencentDB for MySQL with only a URL change).
  - 🟢 Green: auto-convertible (e.g. boto3 S3 → COS, `AmazonS3`→`COSClient`, Oracle JDBC URL/driver → TDSQL PG, embedded `SYSDATE`→`now()`).
  - 🔴 Red: manual (e.g. DynamoDB→TcaplusDB, SCF handler rewrite, products without a C++ SDK, autonomous-transaction semantics in embedded SQL).
- Give 1–2 typical examples per color (file:line). Write "none" if no application code.

## Risk profile
- Rough red/green/blue ratio; external-dependency coupling points; whether tests and build scripts exist; how the target DB mode (Oracle-compat vs PostgreSQL) affects effort; on-prem→managed re-platforming points; embedded-SQL volume; semantic points that cannot be auto-converted.

## Migration recommendation
- List 1–3 viable Tencent Cloud migration paths, each with: target (Tencent Cloud products / DB mode), scope (objects vs application), expected benefit, cost (small/medium/large), key risks. Cite the domain-guide mappings as justification.
- Add a "Manual intervention required" subsection with the minimum steps for each red item.

Output discipline: emit only the sections above as Markdown; no fences, no top-level title, no greeting.