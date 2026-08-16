# mysql-to-tencentdb-mysql -- target specifics

Migrate MySQL stored procedures, functions, and triggers to TencentDB for MySQL / TDSQL for MySQL. Same dialect -- mostly verbatim, only SQL_MODE/reserved-word/charset/shard-key constraints.

## Target

TencentDB for MySQL or TDSQL for MySQL (MySQL-compatible). Connect via the TencentDB endpoint/credentials.

## Grading

Blue = most MySQL objects (same dialect); Green = SQL_MODE-incompatible items, reserved words needing quoting, character-set declarations; Red = TDSQL-distributed auto-increment/shard-key constraints that break existing logic, features relying on unsupported SQL_MODE.

## Build & test

Trial-compile on TencentDB for MySQL (`mysql < <file>` or `psql`-equivalent); static `sqlfluff --dialect mysql`; parity MySQL vs TencentDB; Tencent DTS data verification.

## Red-flag items (manual)

| shard-key / auto-increment constraints | redesign distribution key |
| unsupported SQL_MODE behavior | adjust SQL_MODE or rewrite |

Preserve each red item verbatim and add `-- tmb-uncertain: <reason>` above it; never force-convert.
