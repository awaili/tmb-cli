---
name: oracle-to-tdsql-pg-ora
description: This skill should be used when the user asks to "migrate Oracle to TDSQL", "convert PL/SQL to TDSQL PostgreSQL", "move Oracle stored procedures/packages to TencentDB", or mentions Oracle PL/SQL with a TDSQL for PostgreSQL (formerly TBase) Oracle-compatibility-mode target. It performs the lightest Oracle-to-TencentDB conversion -- most PL/SQL stays verbatim; only incompatible items change.
version: 0.1.0
recipe: oracle-to-tdsql-pg-ora
target: TDSQL for PostgreSQL (Oracle-compatibility mode)
domain_guide: ../../domains/sql.md
scope: [object, application]
intensity: light
languages: [sql]
---

# oracle-to-tdsql-pg-ora

Migrate Oracle PL/SQL (procedures, functions, packages, triggers, views) to TDSQL for PostgreSQL (formerly TBase) in Oracle-compatibility mode — the lightest Oracle→TencentDB path. Keep most PL/SQL verbatim; change only incompatible items.

## When to use

- Oracle PL/SQL codebase moving to TDSQL PG, target DB created in Oracle-compatibility mode.
- Prefer this over the PostgreSQL-mode recipe to minimize rewrite.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The full Oracle→TDSQL PG mapping lives in `../../domains/sql.md` (Section A); recipe-specific specifics, red-flag items, and build/test commands live in `references/details.md`.

1. **Assess** — scan `.sql`/`.pks`/`.pkb`/`.trg`/`.vw` files; grade objects blue/green/red; emit `overview.md`.
2. **Plan** — emit `plan.json`. Target-DB provisioning (`CREATE DATABASE <db> SQL MODE 'oracle';` — immutable after creation) is a mandatory `build_changes` entry and must run before any object compiles.
3. **Transform** — per object by level: blue = emit verbatim; green = apply the Section A change list; red = preserve verbatim and insert `-- tmb-uncertain: <reason>`. Never force-convert red items.
4. **Heal** — feed `sqlfluff`/`pglast`/`psql` errors back; never revert to Oracle syntax to clear an error — fix under the TDSQL PG target.
5. **Report** — blue/green/red counts; red items aligned with `risks[]`.

## Verification

Run `scripts/verify.py <output-dir>` — `sqlfluff --dialect plsql`, `pglast` parse, and optional `psql -f` trial-compile against `TMB_TARGET_DSN` (the target DB must already be in Oracle-compat mode). For source-vs-target output parity and Tencent DTS data verification, see `references/details.md`.

## Resources

- `references/details.md` — target specifics, keep-verbatim / change / red lists, build & test, red-flag items.
- `scripts/verify.py` — deterministic static + dynamic verification runner.
- `assets/plan.example.json` — a concrete example `plan.json` for this recipe.
- `../../domains/sql.md` — full Oracle→TDSQL PG mapping tables (Section A).
- `../../prompts/` — the shared phase engine (`00`–`06`).