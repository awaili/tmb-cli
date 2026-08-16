# sqlserver-to-tdsql-pg -- target specifics

Migrate SQL Server T-SQL stored procedures, functions, and triggers to TDSQL for PostgreSQL. Medium conversion via the T-SQL → PL/pgSQL mapping.

## Target

TDSQL for PostgreSQL (PostgreSQL mode). Standard PL/pgSQL target.

## Grading

Blue = constructs identical in both (rare); Green = the Section C mapping table (`@var`→`var`, `GETDATE`→`now()`, `ISNULL`→`COALESCE`, `TOP n`→`LIMIT n`, `PRINT`→`RAISE NOTICE`, `#tmp`→`CREATE TEMP TABLE`, `BEGIN TRY/CATCH`→`EXCEPTION`, `RAISERROR`→`RAISE`, `CONVERT`→`::cast`, `NEWID()`→`gen_random_uuid()`, `APPLY`→`LATERAL`, output params→`OUT`, `BEGIN TRAN`→`BEGIN`); Red = DDL/index/partition differences, `MERGE` nuances, INSTEAD OF triggers, linked servers / SQL Agent jobs, cross-session global temp (`##gtmp`).

## Build & test

`psql <dsn> -f <file>` compile; static `sqlfluff --dialect postgres` + `pglast`; parity SQL Server vs TDSQL PG; Tencent DTS data verification.

## Red-flag items (manual)

| DDL/index/partition differences | redesign for PG |
| `MERGE` semantic nuances | rewrite as INSERT ... ON CONFLICT |
| INSTEAD OF triggers | rewrite as BEFORE/AFTER triggers |
| linked servers / SQL Agent jobs | foreign-data wrapper / pg_cron |

Preserve each red item verbatim and add `-- tmb-uncertain: <reason>` above it; never force-convert.
