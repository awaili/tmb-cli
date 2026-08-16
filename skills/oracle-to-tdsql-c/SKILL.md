---
name: oracle-to-tdsql-c
description: This skill should be used when the user asks to "migrate Oracle to TDSQL-C", "convert PL/SQL to TDSQL-C PostgreSQL", or mentions Oracle PL/SQL with a TDSQL-C PostgreSQL (cloud-native) target. It performs heavy conversion -- same strict PL/pgSQL mapping as the PostgreSQL-mode recipe, fixed to the TDSQL-C product and connection specifics.
version: 0.1.0
recipe: oracle-to-tdsql-c
target: TDSQL-C PostgreSQL
domain_guide: domains/sql.md
scope: [object, application]
intensity: heavy
languages: [sql]
---

# oracle-to-tdsql-c

Migrate Oracle PL/SQL to TDSQL-C PostgreSQL (cloud-native PG). Heavy, strict PL/pgSQL conversion identical in mapping to the PostgreSQL-mode recipe; this skill fixes the target product and connection details.

## When to use

- Oracle PL/SQL → TDSQL-C PostgreSQL specifically.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The full mapping is in `../../domains/sql.md` (Section B); recipe specifics in `references/details.md`.

1. **Assess** -- scan .sql/.pks/.pkb/.trg/.vw files; grade blue/green/red (mostly green/red).
2. **Plan** -- emit plan.json; PACKAGEs → schema-level items.
3. **Transform** -- apply Section B type + function + structural mappings per object by level.
4. **Heal** -- feed psql/pglast errors back; never revert to Oracle syntax.
5. **Report** -- blue/green/red counts.

## Verification

Run `scripts/verify.py <output-dir>` -- `sqlfluff --dialect postgres`, `pglast`, optional `psql -f` against `TMB_TARGET_DSN`. Parity + DTS in `references/details.md`.

## Resources

- `references/details.md` -- grading, build & test, red-flag items.
- `scripts/verify.py` -- static + dynamic verification runner.
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/sql.md` -- full Section B mapping tables.
- `../../prompts/` -- the shared phase engine (`00`-`06`).
