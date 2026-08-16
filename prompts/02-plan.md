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
- `heal`: suggested build/test commands and heal rounds (CLI flags may override). For SQL Oracle-compat targets, `build` must provision the target DB (`SQL MODE 'oracle'`) before compiling objects.

Requirements:

- `items` covers every blue/green candidate in `FILE_LIST` that matches the recipe; red items go into `risks`, never into `items`.
- `change` must be concrete and executable ("replace call A with B's C method"), never "migrate this file".
- Apply the domain-guide mappings. Under TDSQL PG Oracle-compatibility mode, prefer `blue` for code that can remain verbatim — do not over-rewrite.
- Dependency / driver / **target-DB provisioning** / **connection-config** switches must appear in `build_changes`, not `items`.
- Embedded SQL in application code is converted using `domains/sql.md` mappings but executed as part of the application-scope transform; list these items with `obj_type: "embedded"`.

Output: JSON only.