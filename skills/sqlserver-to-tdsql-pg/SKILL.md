---
name: sqlserver-to-tdsql-pg
description: This skill should be used when the user asks to "migrate SQL Server to TDSQL", "convert T-SQL to PL/pgSQL", "move SQL Server stored procedures to TencentDB PostgreSQL", or mentions SQL Server T-SQL with a TDSQL for PostgreSQL target. Medium conversion -- @var/GETDATE/ISNULL/TOP/PRINT/TRY-CATCH/temp-table mappings.
version: 0.1.0
recipe: sqlserver-to-tdsql-pg
target: TDSQL for PostgreSQL
domain_guide: domains/sql.md
scope: [object, application]
intensity: medium
languages: [sql]
---

# sqlserver-to-tdsql-pg

Migrate SQL Server T-SQL stored procedures, functions, and triggers to TDSQL for PostgreSQL. Medium conversion via the T-SQL → PL/pgSQL mapping.

## When to use

- SQL Server T-SQL codebase → TDSQL PG.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The full mapping is in `../../domains/sql.md` (Section C); recipe specifics in `references/details.md`.

1. **Assess** -- scan .sql files; grade T-SQL constructs blue/green/red.
2. **Plan** -- emit plan.json; list per-object T-SQL→PG changes.
3. **Transform** -- apply Section C mapping per object by level.
4. **Heal** -- feed psql/pglast errors back; never revert to T-SQL syntax.
5. **Report** -- blue/green/red counts.

## Verification

Run `scripts/verify.py <output-dir>` -- `sqlfluff --dialect postgres`, `pglast`, optional `psql -f` against `TMB_TARGET_DSN`. Parity + DTS in `references/details.md`.

## Resources

- `references/details.md` -- grading, build & test, red-flag items.
- `scripts/verify.py` -- static + dynamic verification runner.
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/sql.md` -- full Section C T-SQL → PL/pgSQL mapping table.
- `../../prompts/` -- the shared phase engine (`00`-`06`).
