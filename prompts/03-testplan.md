# 03 — Test-plan phase prompt

> Output: `test-plan.md` (Markdown). Tencent-Cloud-targeted verification and dual-track rollback.

## Placeholders

- `{{PLAN_JSON}}` — plan.json produced by the plan phase
- `{{PROJECT_INFO}}` — project build info (build system, existing tests, test framework, current DB)
- `{{DOMAIN_GUIDE}}` — domain guide (carries per-language build/test commands)

## Body

Using the plan and project info, produce a "test plan" (Markdown, using the section titles given; add no top-level title) that lets a human verify the Tencent Cloud migration and roll back if needed.

Plan:
```json
{{PLAN_JSON}}
```

Project build info:
{{PROJECT_INFO}}

Domain guide:
{{DOMAIN_GUIDE}}

Emit these sections (level-1 `##`):

## Build verification
- Per-language build command and expected result (Java: `mvn -q compile` / `gradle build`; Python: `python -m compileall -q`; C++: `cmake -S . -B build && cmake --build build`). Reference `heal` from plan.json.
- SQL target-DB provisioning (prerequisite, not optional): for TDSQL PG Oracle-compatibility mode, create the target DB first — `CREATE DATABASE <db> SQL MODE 'oracle';` (mode is immutable after creation) — then `psql -f <file>` trial-compile each object; for PostgreSQL mode / TDSQL-C, `psql -f` directly. Run static checks before hitting the DB: `sqlfluff lint --dialect <ansi|plsql|tsql|mysql|postgres>` and `pglast` parse.
- COS connectivity test: obtain temp credentials via STS (`tencentcloudapi.sts` / `tencentcloud.sts`), then a round-trip `put_object`/`get_object`/`delete_object` against a scratch bucket in the target region (e.g. `ap-guangzhou`).
- TencentDB connectivity: JDBC TDSQL PG Connector (or `org.postgresql`) connects and runs a trivial query; verify the driver class and JDBC URL match `build_changes`.
- Residual source-SDK scan (hard gate): grep the output tree for source-SDK references — Python `boto3`/`botocore`/`oss2`/`aliyun-python-sdk`, Java `com.amazonaws`/`software.amazon.awssdk`/`com.aliyun`/`oracle.jdbc`/`ojdbc`, C++ `aws-cpp-sdk`/Alibaba C++ SDK — and for source DB drivers `cx_Oracle`/`oracledb`. Expect **zero** hits (excluding `.tmb/backup/`). Any hit is a failed transform item: re-run transform/heal on that file, or escalate to red if no Tencent equivalent exists.

## Automated tests
- What to run (`mvn test` / `pytest` / `ctest`).
- SQL behavior parity: run the same sample inputs (procedure/function calls, query payloads) against the source DB (Oracle/SQL Server/MySQL) and the TDSQL PG target, and compare outputs row-for-row and type-for-type. This is the primary correctness gate for SQL migration.
- Heal convergence criterion (e.g. "one clean build pass + all sample SQL outputs match ends healing").
- Data verification: use Tencent DTS (Data Transmission Service) for full + incremental data consistency between source and target during the dual-run phase; report row-count and checksum diffs.

## Regression checkpoints
- Behavior invariants for key files; API signatures preserved; stored procedures keep same name/params/return; COS object keys/ACLs/metadata preserved; external interface contracts unchanged.
- Oracle-specific SQL embedded in MyBatis XML / Hibernate native queries / raw JDBC strings runs identically on TDSQL PG (mind Oracle-compat vs PostgreSQL-mode differences).
- List the must-check items corresponding one-to-one with each entry in plan.json `risks[]`.

## Smoke checklist
- Manual must-check: deploy/run the service on Tencent Cloud (CVM or SCF), walk the critical paths, and compare key inputs/outputs against the source system. Numbered list, one sentence each.

## Rollback plan
- `.tmb/backup/` location, `tmb restore` usage, git stash/branch strategy.
- SQL object rollback: `DROP ... CREATE OR REPLACE` in dependency order; keep the source DB online during cutover.
- Dual-track rollback: run the source DB and the TencentDB target in parallel with Tencent DTS bidirectional sync; cut traffic via a feature flag / business switch; decommission the source only after the target is stable. This is the live rollback path.
- Code rollback: keep the old SDK/connection path behind a flag until the Tencent Cloud path is verified in production.

Requirements:

- Commands must be copy-runnable; mark placeholders with `<...>`.
- For SQL without a target DB available, give the two-tier plan: static lint first, target-DB trial compile second.
- Risk items must correspond one-to-one with plan.json `risks[]`; do not omit any.

Output discipline: emit only the sections above as Markdown; no fences, no top-level title, no greeting.