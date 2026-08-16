# Domain guide — SQL / stored procedures (TencentDB target)

> Injected into `{{DOMAIN_GUIDE}}` of assess/plan/transform/testplan/heal. SQL is the primary domain.

## Target databases (the recipe selects one; conversion intensity follows it)

- **TDSQL for PostgreSQL (formerly TBase) — Oracle-compatibility mode**: `CREATE DATABASE <db> SQL MODE 'oracle';` (mode is immutable after creation). Compatible with PL/SQL, PACKAGE, DBMS_OUTPUT/DBMS_LOB/DBMS_RANDOM/DBMS_LOCK/DBMS_SESSION, SYSDATE/SYSTIMESTAMP, ROWNUM/DUAL, MERGE, CONNECT BY, PIVOT, EXECUTE IMMEDIATE + USING + BULK COLLECT INTO, implicit/explicit cursors, SYS_REFCURSOR, exception blocks, pls_integer. **Lightest conversion** — keep code verbatim where possible.
- **TDSQL PG / community PG / TDSQL-C — PostgreSQL mode**: strict PL/pgSQL. **Heavy conversion** — unpack PACKAGEs, replace DBMS_*, map types.
- **TencentDB for MySQL / TDSQL for MySQL**: MySQL-compatible dialect.
- Connections: psql / JDBC (TDSQL PG Connector or `org.postgresql`) / ODBC / OCI (Oracle-compat) / frameworks Hibernate, MyBatis, Spring Boot.

## Section A — Oracle PL/SQL → TDSQL PG Oracle-compatibility mode (`oracle-to-tdsql-pg-ora`)

**Keep verbatim (blue):** NUMBER/VARCHAR2/CHAR/DATE/CLOB/BLOB/LONG/RAW/ROWID, pls_integer/binary_integer, record/collection/object types, PACKAGE and package-level variables, DBMS_OUTPUT/DBMS_LOB/DBMS_ASSERT/DBMS_ALERT/DBMS_LOCK/DBMS_METADATA/DBMS_RANDOM/DBMS_SESSION, SYSDATE/SYSTIMESTAMP, ROWNUM/DUAL, MERGE, CONNECT BY, PIVOT/UNPIVOT, INSERT ALL/FIRST, hints, parallel query, EXECUTE IMMEDIATE + USING + BULK COLLECT INTO, implicit/explicit cursors, SYS_REFCURSOR, DML/DDL triggers, PL/SQL exception blocks, nested subprograms, synonyms, partitioning (RANGE/LIST/HASH), DBLINK to Oracle.

**Change (green, minor):** a few system-package behavioral differences; partition-syntax tweaks; a few reserved words; drop NATIONAL character-set declarations.

**Red (manual):** `UTL_FILE`/`UTL_HTTP`/`UTL_SMTP`/`UTL_INADDR` (absent or incomplete in TDSQL PG), some `DBMS_SQL` overloads, `PRAGMA AUTONOMOUS_TRANSACTION`, DBLINK to non-Oracle, private Oracle system packages, bitmap indexes / materialized-view logs, some hint semantics.

## Section B — Oracle PL/SQL → TDSQL PG / community PG, PostgreSQL mode (`oracle-to-tdsql-pg-pure`, `oracle-to-tdsql-c`)

**Type mapping:** `NUMBER(p,s)`→`numeric(p,s)` (integer-leaning → int/bigint), `VARCHAR2(n)`→`varchar(n)`, `CHAR(n)`→`char(n)`, `DATE`→`timestamp(0)`, `CLOB`→`text`, `BLOB`→`bytea`, `LONG`→`text`, `RAW(n)`→`bytea`, `pls_integer`/`binary_integer`→`int`, `%TYPE`/`%ROWTYPE` preserved, add `boolean`.

**Function/syntax mapping:**
| Oracle | PL/pgSQL |
|---|---|
| `SYSDATE` | `now()` / `clock_timestamp()` |
| `SYSTIMESTAMP` | `clock_timestamp()` |
| `NVL(a,b)` | `COALESCE(a,b)` |
| `DECODE(...)` | `CASE WHEN ... END` |
| `ROWNUM` | `ROW_NUMBER() OVER (...)` |
| `ROWID` | `ctid` (mutable; short-lived positioning only) |
| `DUAL` | drop (PG allows `SELECT 1`) |
| `DBMS_OUTPUT.PUT_LINE` | `RAISE NOTICE` |
| `SUBSTR`/`INSTR`/`LENGTH` | `substr`/`strpos`/`length` (mind argument order) |
| `TO_DATE`/`TO_CHAR` | mostly compatible; mind `MI` vs `MM`, `HH24` |
| `TRUNC(d)` | `date_trunc('day', d)` |
| `ADD_MONTHS(d,n)` | `d + interval 'n months'` |
| `EXECUTE IMMEDIATE ... USING` | `EXECUTE ... USING` |
| `BULK COLLECT INTO` | preserved (PG supports it) |

**Structural mapping:**
- `PACKAGE` → split into a schema: body procedures/functions → schema-level functions/procedures; package variables → a schema-level table / temp table / GUC (`set_config`); `pkg.proc` → `schema.proc`.
- `PRAGMA AUTONOMOUS_TRANSACTION` → red (PG functions cannot control transactions; dblink to a self-connection can simulate).
- `UTL_FILE/HTTP/SMTP` → red (no native PG equivalent; `plpython3u`/`plperlu` or an external service).
- Sequences `seq.NEXTVAL`/`CURRVAL` → `nextval('seq')`/`currval('seq')`.
- Exceptions `NO_DATA_FOUND`/`TOO_MANY_ROWS`/`OTHERS` preserved; `SQLERRM`→`SQLERRM`, `SQLCODE`→`SQLSTATE` (different code system).
- Reduce implicit conversions → explicit `::cast`.
- Cursor FOR loops preserved; row-by-row cursor processing → prefer set-based (see sql-modernize).

## Section C — SQL Server T-SQL → TDSQL PG (`sqlserver-to-tdsql-pg`)

| T-SQL | PL/pgSQL |
|---|---|
| `DECLARE @x INT` | `DECLARE x int;` |
| `@var` | `var` (drop @) |
| `GETDATE()` | `now()` |
| `GETUTCDATE()` | `clock_timestamp()` (mind time zone) |
| `ISNULL(a,b)` | `COALESCE(a,b)` |
| `LEN(s)` | `length(s)` / `char_length(s)` |
| `CHARINDEX(a,b)` | `strpos(b,a)` / `position(a in b)` |
| `TOP n` | `LIMIT n` / `FETCH FIRST n ROWS ONLY` |
| `PRINT 'x'` | `RAISE NOTICE 'x'` |
| `@@IDENTITY` / `SCOPE_IDENTITY()` | `INSERT ... RETURNING id` |
| `#tmp` / `##gtmp` | `CREATE TEMP TABLE` (cross-session global temp → red / regular table + cleanup) |
| `SET NOCOUNT ON` | remove |
| `IF EXISTS(...) DROP TABLE x` | `DROP TABLE IF EXISTS x` |
| `BEGIN TRY ... END CATCH` | `BEGIN ... EXCEPTION WHEN OTHERS THEN ... END` |
| `RAISERROR` | `RAISE` |
| `CONVERT(t,x)` / `CAST(x AS t)` | `x::t` |
| `NEWID()` | `gen_random_uuid()` |
| `QUOTENAME` | `quote_ident` |
| `STRING_SPLIT` | `regexp_split_to_table` / `string_to_array` |
| `PIVOT` | `crosstab` (needs tablefunc) or `CASE` aggregation |
| `APPLY` | `LATERAL` |
| `sp_executesql` | `EXECUTE` + `USING` / `format()` |
| output param `@o OUT` | `OUT o` |
| `BEGIN TRAN/COMMIT/ROLLBACK TRAN` | `BEGIN/COMMIT/ROLLBACK` |

Red: DDL/index/partition differences, `MERGE` semantic nuances, INSTEAD OF triggers, server-level objects (linked servers, SQL Agent jobs).

## Section D — MySQL → TencentDB for MySQL (`mysql-to-tencentdb-mysql`, light)

Same dialect — mostly verbatim. Change only: SQL_MODE-incompatible items, reserved words needing quoting, character-set declarations, and TDSQL-distributed auto-increment/shard-key constraints (flag these).

## Section E — MySQL → TDSQL PG (`mysql-to-tdsql-pg`, medium)

Drop `DELIMITER`; drop `@` from procedure variables; `IFNULL`→`COALESCE`; `DATE_FORMAT`→`to_char`; `FROM_UNIXTIME`→`to_timestamp`; `GROUP_CONCAT`→`string_agg`; `AUTO_INCREMENT`→`SERIAL`/`IDENTITY`; backtick identifiers→double quotes; `ON DUPLICATE KEY UPDATE`→`ON CONFLICT DO UPDATE`; `LIMIT m,n`→`LIMIT n OFFSET m`; `&&`/`||`→`AND`/`OR` (note: PG `||` is string concatenation).

## Section F — sql-modernize (`sql-modernize-tencent`, within-dialect)

- Row-by-row cursor loops → set-based `UPDATE/DELETE ... WHERE`.
- Deprecated functions → modern equivalents.
- Add `EXCEPTION` handling and logging.
- Naming normalization (snake_case); bound dynamic SQL via `format()`/`USING` to prevent injection.

## Embedded SQL in application code

SQL embedded in application code is converted using the same mappings above, but it is executed as part of the **application-scope** transform (plan `obj_type: "embedded"`), not the standalone-SQL transform. Locations to scan and convert:

- Java: MyBatis mapper XML (`<select>/<update>` bodies), JPA/Hibernate native queries (`@Query(nativeQuery=true)`, `createNativeQuery`), HQL (dialect-dependent — verify against TDSQL PG), raw JDBC strings (`Statement`/`PreparedStatement` SQL), Spring `JdbcTemplate` query strings.
- Python: `cursor.execute("...")` strings, SQLAlchemy `text()` / raw `select()`, pandas `read_sql` queries.
- C++: `libpqxx`/`libpq` query strings, embedded SQL in Pro*C leftovers.

For embedded SQL under TDSQL PG Oracle-compatibility mode, prefer keeping Oracle SQL verbatim (blue) when the driver/target supports it; under PostgreSQL mode, apply the Section B/C/E mappings to each embedded statement. Red items (e.g. `UTL_FILE` referenced in dynamic SQL, autonomous-transaction semantics) are preserved and marked `tmb-uncertain` in the host file (use the host language's comment syntax, not `--`).

## Verification

- Static: `sqlfluff lint --dialect <ansi|plsql|tsql|mysql|postgres>`; `pglast` parse check.
- Dynamic: TDSQL PG (for Oracle-compat mode, first create the DB with `SQL MODE 'oracle'`) → `psql -f <file>` trial compile; JDBC TDSQL PG Connector runs sample calls and compares same-input/same-output row-for-row and type-for-type.
- Data verification: Tencent DTS (Data Transmission Service) for full + incremental consistency between source and target DBs; report row-count and checksum diffs.
- Self-heal: feed lint/parse/compile errors back.

## Output constraints

- Keep object names/signatures/return types unchanged unless CHANGE_SPEC explicitly requires otherwise.
- When a file holds multiple objects, keep all of them; change only the hit green items.
- Incompatible items: **preserve verbatim** and add `-- tmb-uncertain: <reason>`; never force-convert.