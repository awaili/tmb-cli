---
name: mysql-to-tdsql-pg
description: This skill should be used when the user asks to "migrate MySQL to TDSQL", "convert MySQL stored procedures to PostgreSQL", "move MySQL to TencentDB PostgreSQL", or mentions MySQL procedures/functions with a TDSQL for PostgreSQL target. Medium conversion -- DELIMITER/IFNULL/DATE_FORMAT/GROUP_CONCAT/backtick mappings.
version: 0.1.0
recipe: mysql-to-tdsql-pg
target: TDSQL for PostgreSQL
domain_guide: domains/sql.md
scope: [object, application]
intensity: medium
languages: [sql]
---

# mysql-to-tdsql-pg

Migrate MySQL stored procedures, functions, and triggers to TDSQL for PostgreSQL. Medium conversion via the MySQL → PL/pgSQL mapping.

## When to use

- MySQL stored procedures/functions/triggers → TDSQL PG.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The full mapping is in `../../domains/sql.md` (Section E); recipe specifics in `references/details.md`.

1. **Assess** -- scan .sql files; grade MySQL constructs blue/green/red.
2. **Plan** -- emit plan.json; list per-object MySQL→PG changes.
3. **Transform** -- apply Section E mapping per object by level.
4. **Heal** -- feed psql/pglast errors back; never revert to MySQL syntax.
5. **Report** -- blue/green/red counts.

## Verification

Run `scripts/verify.py <output-dir>` -- `sqlfluff --dialect postgres`, `pglast`, optional `psql -f` against `TMB_TARGET_DSN`. Parity + DTS in `references/details.md`.

## Resources

- `references/details.md` -- grading, build & test, red-flag items.
- `scripts/verify.py` -- static + dynamic verification runner.
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/sql.md` -- full Section E MySQL → PL/pgSQL mapping list.
- `../../prompts/` -- the shared phase engine (`00`-`06`).
