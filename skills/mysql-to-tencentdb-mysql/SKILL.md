---
name: mysql-to-tencentdb-mysql
description: This skill should be used when the user asks to "migrate MySQL to TencentDB", "move MySQL to TDSQL for MySQL", or mentions MySQL with a TencentDB for MySQL / TDSQL for MySQL target. Light conversion -- same dialect, only SQL_MODE/reserved-word/shard-key constraints.
version: 0.1.0
recipe: mysql-to-tencentdb-mysql
target: TencentDB for MySQL / TDSQL for MySQL
domain_guide: domains/sql.md
scope: [object, application]
intensity: light
languages: [sql]
---

# mysql-to-tencentdb-mysql

Migrate MySQL stored procedures, functions, and triggers to TencentDB for MySQL / TDSQL for MySQL. Same dialect -- mostly verbatim, only SQL_MODE/reserved-word/charset/shard-key constraints.

## When to use

- MySQL → TencentDB for MySQL or TDSQL for MySQL (stay on a MySQL-compatible target).

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). Recipe specifics in `references/details.md`; full notes in `../../domains/sql.md` (Section D).

1. **Assess** -- scan .sql files; most objects blue; flag SQL_MODE/reserved-word/shard-key items.
2. **Plan** -- emit plan.json; build_changes for any SQL_MODE/charset tweaks.
3. **Transform** -- blue = verbatim; green = SQL_MODE/reserved-word/charset fixes; red = shard-key/auto-increment constraints that break logic.
4. **Heal** -- feed mysql/psql errors back; minimal.
5. **Report** -- blue/green/red counts.

## Verification

Run `scripts/verify.py <output-dir>` -- `sqlfluff --dialect mysql`; optional trial-compile via `TMB_TARGET_DSN`. Parity + DTS in `references/details.md`.

## Resources

- `references/details.md` -- grading, build & test, red-flag items.
- `scripts/verify.py` -- static + dynamic verification runner (MySQL dialect).
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/sql.md` -- Section D (MySQL → TencentDB for MySQL) notes.
- `../../prompts/` -- the shared phase engine (`00`-`06`).
