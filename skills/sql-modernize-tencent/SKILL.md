---
name: sql-modernize-tencent
description: This skill should be used when the user asks to "modernize SQL on TencentDB", "refactor stored procedures", "replace cursor loops with set-based SQL", "add exception handling to procedures", or wants within-dialect SQL cleanup on an existing TencentDB target (TDSQL PG / TDSQL-C / TencentDB for MySQL) without changing dialect.
version: 0.1.0
recipe: sql-modernize-tencent
target: same TencentDB dialect
domain_guide: domains/sql.md
scope: [object, application]
intensity: medium
languages: [sql]
---

# sql-modernize-tencent

Modernize SQL/stored procedures within a TencentDB dialect -- cursor loops to set-based, deprecated functions, exception handling, naming, bound dynamic SQL. No dialect change.

## When to use

- Legacy SQL on an existing TencentDB target needing cleanup/performance/safety work, no dialect change.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). Refactor list in `../../domains/sql.md` (Section F); specifics in `references/details.md`.

1. **Assess** -- scan for row-by-row cursor loops, deprecated functions, missing EXCEPTION handlers, dynamic SQL without binds.
2. **Plan** -- emit plan.json; list per-object refactors.
3. **Transform** -- apply Section F refactors per object by level.
4. **Heal** -- feed psql/sqlfluff errors back; preserve behavior.
5. **Report** -- blue/green/red counts + behavior-parity result.

## Verification

Run `scripts/verify.py <output-dir>` -- `sqlfluff --dialect postgres` (default; override for MySQL targets), `pglast`, optional `psql -f` against `TMB_TARGET_DSN`. Behavior parity before/after in `references/details.md`.

## Resources

- `references/details.md` -- refactor list, build & test, red-flag items.
- `scripts/verify.py` -- static + dynamic verification runner.
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/sql.md` -- Section F within-dialect refactor list.
- `../../prompts/` -- the shared phase engine (`00`-`06`).
