# oracle-to-tdsql-pg-pure — target specifics

Full mapping tables are in `../../domains/sql.md` (Section B). This file holds recipe-specific grading and operational detail.

## Target

TDSQL for PostgreSQL (PostgreSQL mode) or community PostgreSQL. No `SQL MODE 'oracle'` — standard PL/pgSQL.

## Grading

### Blue (keep verbatim)
Rare in this heavy recipe: plain `SELECT/INSERT/UPDATE/DELETE` with no Oracle-specific functions/types; `%TYPE`/`%ROWTYPE`; cursor FOR loops; `EXECUTE ... USING`; `BULK COLLECT INTO` (PG-supported).

### Green (auto-convert — apply Section B)
- Types: `NUMBER`→`numeric`/`int`/`bigint`, `VARCHAR2`→`varchar`, `DATE`→`timestamp(0)`, `CLOB`→`text`, `BLOB`→`bytea`, `pls_integer`→`int`.
- Functions: `SYSDATE`→`now()`, `NVL`→`COALESCE`, `DECODE`→`CASE`, `ROWNUM`→`ROW_NUMBER() OVER (...)`, `DBMS_OUTPUT.PUT_LINE`→`RAISE NOTICE`, `TRUNC(d)`→`date_trunc('day', d)`, `ADD_MONTHS`→`interval`.
- Structure: `PACKAGE`→schema split (body procs→schema procs; package vars→schema table / temp table / GUC); `seq.NEXTVAL`→`nextval('seq')`; `SQLCODE`→`SQLSTATE`; explicit `::cast`.

### Red (manual — preserve + `-- tmb-uncertain`)
`PRAGMA AUTONOMOUS_TRANSACTION` (PG functions can't control transactions), `UTL_FILE`/`UTL_HTTP`/`UTL_SMTP` (no native PG equivalent), package variables needing persistent state, `DBMS_SQL` dynamic-describe usage.

## Build & test

- `psql -d <db> -f <file>` compile (PG mode, no special provisioning).
- Static: `sqlfluff lint --dialect postgres`; `pglast` parse.
- Parity: same calls on Oracle vs PG; compare row-for-row / type-for-type. Primary gate.
- Data: Tencent DTS full + incremental consistency.
- Self-heal: feed `psql`/`pglast` errors back; never revert to Oracle syntax.

## Red-flag items (manual)

| item | min human step |
|---|---|
| `PRAGMA AUTONOMOUS_TRANSACTION` | dblink to a self-connection to simulate an autonomous tx |
| `UTL_FILE`/`UTL_HTTP`/`UTL_SMTP` | `plpython3u`/`plperlu` or external service |
| package-level mutable state | schema-level table / temp table / GUC (`set_config`) |
| `DBMS_SQL` describe/dynamic | rewrite with `EXECUTE` + `USING` / `format()` |

Preserve red items verbatim + `-- tmb-uncertain: <reason>`; never force-convert.