# oracle-to-tdsql-pg-ora — target specifics

Detailed recipe content. The full mapping tables are in `../../domains/sql.md` (Section A); this file holds recipe-specific grading and operational detail.

## Target

TDSQL for PostgreSQL (formerly TBase), Oracle-compatibility mode. Provision with:

```sql
CREATE DATABASE <db> SQL MODE 'oracle';
```

The mode is **immutable after creation** — this is a build prerequisite, not optional. The DB must exist before any object is trial-compiled.

## Grading

### Blue (keep verbatim)
NUMBER/VARCHAR2/CHAR/DATE/CLOB/BLOB/LONG/RAW/ROWID, pls_integer/binary_integer, record/collection/object types, PACKAGE and package-level variables, DBMS_OUTPUT/DBMS_LOB/DBMS_ASSERT/DBMS_ALERT/DBMS_LOCK/DBMS_METADATA/DBMS_RANDOM/DBMS_SESSION, SYSDATE/SYSTIMESTAMP, ROWNUM/DUAL, MERGE, CONNECT BY, PIVOT/UNPIVOT, INSERT ALL/FIRST, hints, parallel query, EXECUTE IMMEDIATE + USING + BULK COLLECT INTO, implicit/explicit cursors, SYS_REFCURSOR, DML/DDL triggers, PL/SQL exception blocks, nested subprograms, synonyms, partitioning (RANGE/LIST/HASH), DBLINK to Oracle.

### Green (auto-convert)
Minor system-package behavioral differences; partition-syntax tweaks; a few reserved words; drop NATIONAL character-set declarations.

### Red (manual — preserve + `-- tmb-uncertain`)
`UTL_FILE`/`UTL_HTTP`/`UTL_SMTP`/`UTL_INADDR` (absent or incomplete in TDSQL PG), some `DBMS_SQL` overloads, `PRAGMA AUTONOMOUS_TRANSACTION`, DBLINK to non-Oracle, private Oracle system packages, bitmap indexes / materialized-view logs, some hint semantics.

## Build & test

- Provision: `psql -d postgres -c "CREATE DATABASE <db> SQL MODE 'oracle';"` then `psql -d <db> -f <file>` per object.
- Static: `sqlfluff lint --dialect plsql <file>`; `pglast` parse (PG-family parse check).
- Parity: run the same procedure/function calls on Oracle and TDSQL PG; compare outputs row-for-row and type-for-type. Primary correctness gate.
- Data: Tencent DTS (Data Transmission Service) full + incremental consistency; report row-count and checksum diffs.
- Self-heal: feed `psql`/`sqlfluff` errors back; never revert Oracle syntax to clear an error.

## Red-flag items (manual)

| item | min human step |
|---|---|
| `UTL_FILE` file I/O | replace with `plpython3u` / `plperlu` or an external file service |
| `UTL_HTTP`/`UTL_SMTP` | external HTTP/SMTP service or `plpython3u` |
| `PRAGMA AUTONOMOUS_TRANSACTION` | dblink to a self-connection to simulate an autonomous tx |
| DBLINK to non-Oracle | foreign-data wrapper for the non-Oracle source |
| private Oracle system packages | rewrite against supported DBMS_* or application code |
| bitmap indexes / materialized-view logs | redesign indexing/refresh strategy |

Preserve each red item verbatim and add `-- tmb-uncertain: <reason>` above it; never force-convert.