# sql-modernize-tencent -- target specifics

Modernize SQL/stored procedures within a TencentDB dialect -- cursor loops to set-based, deprecated functions, exception handling, naming, bound dynamic SQL. No dialect change.

## Target

The existing TencentDB target (TDSQL PG / TDSQL-C / TencentDB for MySQL). Default static dialect is postgres; set `--dialect` / edit the script for MySQL targets.

## Grading

Blue = already-modern SQL; Green = Section F refactors (cursor loops → set-based `UPDATE/DELETE ... WHERE`; deprecated functions → modern equivalents; add `EXCEPTION` handling; snake_case naming; bound dynamic SQL via `format()`/`USING`); Red = side-effecting cursor loops that cannot be safely set-converted, dynamic SQL whose bind structure is unclear.

## Build & test

Trial-compile on the target TencentDB; static lint; **behavior parity** -- same outputs before and after the refactor (the primary gate for this recipe).

## Red-flag items (manual)

| side-effecting cursor loops | keep loop, add EXCEPTION |
| opaque dynamic SQL | bind with format()/USING after manual review |

Preserve each red item verbatim and add `-- tmb-uncertain: <reason>` above it; never force-convert.
