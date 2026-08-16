# mysql-to-tdsql-pg -- target specifics

Migrate MySQL stored procedures, functions, and triggers to TDSQL for PostgreSQL. Medium conversion via the MySQL → PL/pgSQL mapping.

## Target

TDSQL for PostgreSQL (PostgreSQL mode). Standard PL/pgSQL target.

## Grading

Blue = plain ANSI SQL shared by both; Green = Section E mapping (drop `DELIMITER`; drop `@` from proc vars; `IFNULL`→`COALESCE`; `DATE_FORMAT`→`to_char`; `FROM_UNIXTIME`→`to_timestamp`; `GROUP_CONCAT`→`string_agg`; `AUTO_INCREMENT`→`SERIAL`/`IDENTITY`; backticks→double quotes; `ON DUPLICATE KEY UPDATE`→`ON CONFLICT DO UPDATE`; `LIMIT m,n`→`LIMIT n OFFSET m`; `&&`/`||`→`AND`/`OR`); Red = MySQL-specific features with no PG equivalent; stored functions with side effects.

## Build & test

`psql <dsn> -f <file>` compile; static `sqlfluff --dialect postgres` + `pglast`; parity MySQL vs TDSQL PG; Tencent DTS data verification.

## Red-flag items (manual)

| MySQL-specific features (no PG equiv) | rewrite or escalate |
| stored functions with side effects | convert to procedures |

Preserve each red item verbatim and add `-- tmb-uncertain: <reason>` above it; never force-convert.
