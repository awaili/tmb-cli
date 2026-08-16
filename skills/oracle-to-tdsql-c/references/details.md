# oracle-to-tdsql-c -- target specifics

Migrate Oracle PL/SQL to TDSQL-C PostgreSQL (cloud-native PG). Heavy, strict PL/pgSQL conversion identical in mapping to the PostgreSQL-mode recipe; this skill fixes the target product and connection details.

## Target

TDSQL-C PostgreSQL (cloud-native, PG-compatible). No Oracle-compatibility mode. Connect via the TDSQL-C endpoint/credentials.

## Grading

Same as `oracle-to-tdsql-pg-pure`: blue = plain PG-compatible SQL; green = Section B type/function/structural mapping; red = `PRAGMA AUTONOMOUS_TRANSACTION`, `UTL_FILE/HTTP/SMTP`, package-state variables.

## Build & test

`psql <dsn> -f <file>` compile; static `sqlfluff --dialect postgres` + `pglast`; parity Oracle vs TDSQL-C; Tencent DTS data verification.

## Red-flag items (manual)

| `PRAGMA AUTONOMOUS_TRANSACTION` | dblink self-connection simulation |
| `UTL_FILE/HTTP/SMTP` | plpython3u / external service |
| package-level mutable state | schema table / temp table / GUC |

Preserve each red item verbatim and add `-- tmb-uncertain: <reason>` above it; never force-convert.
