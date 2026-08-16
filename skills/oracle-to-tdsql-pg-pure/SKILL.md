---
name: oracle-to-tdsql-pg-pure
description: This skill should be used when the user asks to "migrate Oracle to PostgreSQL", "convert PL/SQL to PL/pgSQL", "move Oracle packages to TDSQL PG PostgreSQL mode", or mentions Oracle PL/SQL with a TDSQL for PostgreSQL (PostgreSQL mode) or community PostgreSQL target. It performs heavy conversion — strict PL/pgSQL mapping, unpack PACKAGEs, replace DBMS_*. Use when Oracle-compatibility mode is not available.
version: 0.1.0
recipe: oracle-to-tdsql-pg-pure
target: TDSQL for PostgreSQL (PostgreSQL mode) / community PostgreSQL
domain_guide: ../../domains/sql.md
scope: [object, application]
intensity: heavy
languages: [sql]
---

# oracle-to-tdsql-pg-pure

Migrate Oracle PL/SQL to TDSQL for PostgreSQL in PostgreSQL mode (or community PostgreSQL). Heavy, strict PL/pgSQL conversion: type mapping, function mapping, PACKAGE→schema split, DBMS_* replacement.

## When to use

- Oracle PL/SQL → TDSQL PG PostgreSQL mode or community PG, where Oracle-compatibility mode is not an option.

## Procedure

Drive the four-phase engine in `../../prompts/`. The full mapping is in `../../domains/sql.md` (Section B); recipe specifics in `references/details.md`.

1. **Assess** — grade objects blue/green/red. Heavy recipe: most objects are green (need mapping) or red (autonomous tx, UTL_*).
2. **Plan** — `plan.json`; PACKAGEs become multiple schema-level items; package-variable state stores listed as build_changes.
3. **Transform** — apply Section B type + function + structural mappings; blue items rare.
4. **Heal** — feed `psql`/`pglast` errors back; never revert to Oracle syntax to clear an error.
5. **Report** — blue/green/red counts.

## Verification

Run `scripts/verify.py <output-dir>` — `sqlfluff --dialect postgres`, `pglast` parse, optional `psql -f` against `TMB_TARGET_DSN`. Parity + DTS in `references/details.md`.

## Resources

- `references/details.md` — grading, structural mapping notes, build & test, red-flag items.
- `scripts/verify.py` — static + dynamic verification runner.
- `assets/plan.example.json` — concrete example `plan.json`.
- `../../domains/sql.md` — full Section B mapping tables.
- `../../prompts/` — the shared phase engine.