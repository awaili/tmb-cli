#!/usr/bin/env python3
"""Generate the remaining 11 tmb skills in standard structure.
Uses string.Template ($var) to avoid JSON brace conflicts."""
import os, string, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "skills"

SQL_VERIFY = '''#!/usr/bin/env python3
"""Verify migrated SQL for $id.

Static: sqlfluff lint --dialect $dialect$pgnote, pglast parse$pgnote2.
Dynamic (optional): psql -f trial-compile against TMB_TARGET_DSN.
Exit non-zero on any error.
"""
import os, sys, subprocess, glob, shutil

DIALECT = "$dialect"
PG_PARSE = $pg_parse
EXTS = (".sql", ".pks", ".pkb", ".trg", ".vw", ".func")
SKIP = (".tmb/backup", "/.git/")


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError:
        return None


def skipped(p):
    return any(s in p for s in SKIP)


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    files = [f for f in glob.glob(os.path.join(root, "**", "*"), recursive=True)
             if f.endswith(EXTS) and not skipped(f)]
    if not files:
        print("no SQL files found under", root)
        return 0
    fails = 0

    if shutil.which("sqlfluff"):
        r = run(["sqlfluff", "lint", "--dialect", DIALECT, *files])
        if r is None:
            print("[sqlfluff] failed to run")
        elif r.returncode == 2:
            print("[sqlfluff] PARSE errors:\\n" + r.stdout)
            fails += 1
        elif r.returncode == 1:
            print("[sqlfluff] lint issues (non-fatal):\\n" + r.stdout[-800:])
    else:
        print("[skip] sqlfluff not installed")

    if PG_PARSE:
        try:
            import pglast  # noqa
            for f in files:
                try:
                    pglast.parse(open(f, encoding="utf-8").read())
                except Exception as e:
                    print(f"[pglast] {f}: {e}")
                    fails += 1
        except ImportError:
            print("[skip] pglast not installed")

    dsn = os.environ.get("TMB_TARGET_DSN")
    if dsn and shutil.which("psql"):
        for f in files:
            r = run(["psql", dsn, "-v", "ON_ERROR_STOP=1", "-f", f])
            if r and r.returncode != 0:
                print(f"[psql] {f} compile failed:\\n" + r.stderr)
                fails += 1
    elif dsn:
        print("[skip] psql not installed but TMB_TARGET_DSN set")

    print("verify:", "FAIL" if fails else "OK", f"({len(files)} files)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
'''

RESIDUAL_VERIFY = '''#!/usr/bin/env python3
"""Hard gate: scan migrated code for residual source-SDK references ($id).

Target: zero hits (excluding .tmb/backup and .git). Any residual = incomplete migration.
"""
import os, sys, re

PATTERNS = [
    r"\\bboto3\\b", r"\\bbotocore\\b", r"\\boss2\\b", r"aliyun[-_]python[-_]sdk",
    r"com\\.alibaba", r"com\\.aliyun", r"software\\.amazon\\.awssdk", r"com\\.amazonaws",
    r"\\baws-cpp-sdk\\b", r"oracle\\.jdbc", r"\\bojdbc\\b", r"\\bcx_Oracle\\b", r"\\boracledb\\b",
    r"com\\.google\\.cloud", r"google\\.cloud", r"google-cloud-", r"cloud\\.google\\.com/go",
    r"com\\.azure", r"com\\.microsoft\\.azure", r"\\bazure\\.storage\\b", r"\\bazure\\.identity\\b", r"azure-mgmt-", r"Microsoft\\.Azure", r"github\\.com/Azure/azure-sdk-for-go",
    r"github\\.com/aws/aws-sdk-go", r"github\\.com/aliyun/aliyun-oss-go-sdk", r"github\\.com/aliyun/aliyun-(?:cloudapi-|go-sdk)",
    # JS/TS (Node.js): AWS v2/v3, Alibaba, GCP, Azure
    r"@aws-sdk/", r"\\baws-sdk\\b(?!-go)", r"\\bali-oss\\b", r"@alicloud/", r"@google-cloud/", r"@azure/",
    # C# / .NET: AWS, Alibaba, GCP, Azure (PascalCase namespaces)
    r"\\bAWSSDK\\.", r"Amazon\\.S3", r"AmazonS3Client", r"Aliyun\\.OSS", r"Google\\.Cloud\\.",
    r"Azure\\.Storage", r"Azure\\.Identity", r"MicrosoftAzure.Storage",
    r"Oracle\\.ManagedDataAccess", r"OracleConnection", r"MySqlConnector", r"MySql\\.Data",
    # PHP: AWS/Alibaba/GCP/Azure + Oracle/MySQL drivers (namespaces use backslash; '.' wildcard matches it)
    r"aws/aws-sdk-php", r"aliyuncs/oss-sdk-php", r"google/cloud-", r"microsoft/azure-storage",
    r"Aws.S3", r"OSS.OssClient", r"Google.Cloud", r"oci_connect", r"\\bmysqli_connect\\b",
    # Ruby: AWS/Alibaba/GCP/Azure + Oracle/MySQL drivers
    r"aws-sdk-s3", r"Aws::S3::", r"Aliyun::OSS", r"Google::Cloud", r"Azure::Storage",
    r"azure-storage-blob", r"ruby-oci8", r"\\bOCI8\\b", r"\\bmysql2\\b",
]
EXTS = (".py", ".java", ".kt", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx",
        ".cpp", ".cc", ".h", ".hpp", ".cxx", ".go", ".cs", ".csx", ".php", ".rb",
        ".xml", ".yml", ".yaml", ".properties", ".gradle", ".txt", ".cmake",
        ".mod", ".sum", ".csproj", ".fsproj", ".vbproj", ".props", ".targets")
NAMED = ("pom.xml", "CMakeLists.txt", "go.mod", "go.sum",
         "package.json", "composer.json", "gemfile", "packages.config")


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    rx = re.compile("|".join(PATTERNS))
    hits = []
    for dp, dn, fn in os.walk(root):
        if ".tmb/backup" in dp or "/.git/" in dp:
            continue
        for f in fn:
            p = os.path.join(dp, f)
            if not (f in NAMED or f.endswith(EXTS)):
                continue
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            for m in rx.findall(txt):
                hits.append((p, m))
    if hits:
        print("residual source-SDK references found:")
        for p, m in hits:
            print(f"  {p}: {m}")
        print(f"\\n{len(hits)} hit(s) -- migration incomplete.")
        return 1
    print("residual source-SDK scan: OK (0 hits)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

ONPREM_VERIFY = '''#!/usr/bin/env python3
"""Verify migrated code/config for onprem-to-tencent ($id).

Checks that connection configs no longer point at self-hosted hosts
(localhost / 127.0.0.1 / 192.168.* / 10.* / 172.16-31.* placeholders left in
config), and that Tencent Cloud regions/credentials are present. Warnings only
-- review manually. Exit non-zero if self-hosted endpoints remain in config.
"""
import os, sys, re

CFG_EXT = (".yml", ".yaml", ".properties", ".env", ".conf", ".ini", ".toml", ".py", ".xml", ".json")
SELF_HOST = re.compile(r"(\\b127\\.0\\.0\\.1\\b|\\blocalhost\\b|\\b192\\.168\\.\\d|\\b10\\.\\d|\\b172\\.(1[6-9]|2[0-9]|3[01])\\.)")
TENCENT = re.compile(r"ap-[a-z]+\\d?|TENCENTCLOUD_SECRET_ID|cos\\.ap-|tencentcloudapi\\.com")


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    leftover, has_tencent = [], False
    for dp, dn, fn in os.walk(root):
        if ".tmb/backup" in dp or "/.git/" in dp:
            continue
        for f in fn:
            if not f.endswith(CFG_EXT):
                continue
            p = os.path.join(dp, f)
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            if TENCENT.search(txt):
                has_tencent = True
            for m in SELF_HOST.findall(txt):
                leftover.append((p, m))
    print("tencent config present:", "yes" if has_tencent else "NO -- check credentials/region")
    if leftover:
        print("self-hosted endpoints still in config (review):")
        for p, m in leftover:
            print(f"  {p}: {m}")
        return 1
    print("self-hosted endpoint scan: OK (none in config)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

LANG_VERIFY = '''#!/usr/bin/env python3
"""Verify language-modernized code for lang-modernize ($id).

Runs the per-language build and test commands if available; reports pass/fail.
No source-SDK scan (this recipe is language-version only, not cloud migration).
"""
import os, sys, subprocess, shutil

BUILDS = {
    "java": lambda root: shutil.which("mvn") and subprocess.run(["mvn", "-q", "-o", "compile"], cwd=root, capture_output=True, text=True),
    "python": lambda root: subprocess.run([sys.executable, "-m", "compileall", "-q", root], capture_output=True, text=True),
    "go": lambda root: shutil.which("go") and subprocess.run(["go", "build", "./..."], cwd=root, capture_output=True, text=True),
    "javascript": lambda root: shutil.which("npm") and subprocess.run(["npm", "--silent", "run", "--if-present", "build"], cwd=root, capture_output=True, text=True),
    "csharp": lambda root: shutil.which("dotnet") and subprocess.run(["dotnet", "build", "--nologo"], cwd=root, capture_output=True, text=True),
    "php": lambda root: shutil.which("php") and subprocess.run(
        "for f in `find . -name '*.php' -not -path '*/.tmb/*' -not -path '*/.git/*'`; do php -l $$f || exit 1; done",
        shell=True, cwd=root, capture_output=True, text=True),
    "ruby": lambda root: shutil.which("ruby") and subprocess.run(
        "for f in `find . -name '*.rb' -not -path '*/.tmb/*' -not -path '*/.git/*'`; do ruby -c $$f >/dev/null || exit 1; done",
        shell=True, cwd=root, capture_output=True, text=True),
}


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    fails = 0
    for lang, fn in BUILDS.items():
        r = fn(root)
        if r is None:
            print(f"[skip] {lang}: toolchain not installed")
        elif r.returncode != 0:
            print(f"[{lang}] build FAIL\\n" + (r.stderr or r.stdout)[-2000:])
            fails += 1
        else:
            print(f"[{lang}] build OK")
    print("verify:", "FAIL" if fails else "OK")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
'''

SKILL_TPL = string.Template('''---
name: $name
description: $description
version: 0.1.0
recipe: $id
target: $target
domain_guide: $domain_guide
scope: $scope
intensity: $intensity
languages: $languages
---

# $id

$purpose

## When to use

$when_to_use

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). $procedure_note

1. **Assess** -- $assess
2. **Plan** -- $plan
3. **Transform** -- $transform
4. **Heal** -- $heal
5. **Report** -- $report

## Verification

$verification

## Resources

- `references/details.md` -- $details_blurb
- `scripts/verify.py` -- $verify_blurb
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/$domain_file` -- $domain_ref
- `../../prompts/` -- the shared phase engine (`00`-`06`).
''')

DETAILS_TPL = string.Template('''# $id -- target specifics

$intro

## Target

$target_detail

## Grading

$grading

## Build & test

$build_test

## Red-flag items (manual)

$red_table

Preserve each red item verbatim and add $uncertain above it; never force-convert.
''')

# ---------- per-skill data ----------
SQL = "domains/sql.md"
CODE = ("[domains/java.md, domains/python.md, domains/cpp.md, domains/go.md, "
        "domains/javascript.md, domains/csharp.md, domains/php.md, domains/ruby.md]")

SKILLS = [
 dict(id="oracle-to-tdsql-c",
   name="oracle-to-tdsql-c",
   description='This skill should be used when the user asks to "migrate Oracle to TDSQL-C", "convert PL/SQL to TDSQL-C PostgreSQL", or mentions Oracle PL/SQL with a TDSQL-C PostgreSQL (cloud-native) target. It performs heavy conversion -- same strict PL/pgSQL mapping as the PostgreSQL-mode recipe, fixed to the TDSQL-C product and connection specifics.',
   target="TDSQL-C PostgreSQL", domain_guide=SQL, scope="[object, application]", intensity="heavy",
   languages="[sql]", domain_file="sql.md",
   purpose="Migrate Oracle PL/SQL to TDSQL-C PostgreSQL (cloud-native PG). Heavy, strict PL/pgSQL conversion identical in mapping to the PostgreSQL-mode recipe; this skill fixes the target product and connection details.",
   when_to_use="- Oracle PL/SQL → TDSQL-C PostgreSQL specifically.",
   procedure_note="The full mapping is in `../../domains/sql.md` (Section B); recipe specifics in `references/details.md`.",
   assess="scan .sql/.pks/.pkb/.trg/.vw files; grade blue/green/red (mostly green/red).",
   plan="emit plan.json; PACKAGEs → schema-level items.",
   transform="apply Section B type + function + structural mappings per object by level.",
   heal="feed psql/pglast errors back; never revert to Oracle syntax.",
   report="blue/green/red counts.",
   verification="Run `scripts/verify.py <output-dir>` -- `sqlfluff --dialect postgres`, `pglast`, optional `psql -f` against `TMB_TARGET_DSN`. Parity + DTS in `references/details.md`.",
   details_blurb="grading, build & test, red-flag items.",
   verify_blurb="static + dynamic verification runner.",
   domain_ref="full Section B mapping tables.",
   dialect="postgres", pg_parse="True", pgnote="", pgnote2="",
   target_detail="TDSQL-C PostgreSQL (cloud-native, PG-compatible). No Oracle-compatibility mode. Connect via the TDSQL-C endpoint/credentials.",
   grading="Same as `oracle-to-tdsql-pg-pure`: blue = plain PG-compatible SQL; green = Section B type/function/structural mapping; red = `PRAGMA AUTONOMOUS_TRANSACTION`, `UTL_FILE/HTTP/SMTP`, package-state variables.",
   build_test="`psql <dsn> -f <file>` compile; static `sqlfluff --dialect postgres` + `pglast`; parity Oracle vs TDSQL-C; Tencent DTS data verification.",
   red_table="| `PRAGMA AUTONOMOUS_TRANSACTION` | dblink self-connection simulation |\n| `UTL_FILE/HTTP/SMTP` | plpython3u / external service |\n| package-level mutable state | schema table / temp table / GUC |",
   uncertain="`-- tmb-uncertain: <reason>`",
   plan_recipe="oracle-to-tdsql-c", plan_target="TDSQL-C PostgreSQL",
   plan_strategy="Strict PL/pgSQL mapping (Section B), fixed to TDSQL-C target.",
   plan_build='[{"file":"db/00_schema.sql","change":"CREATE SCHEMA billing; package vars → billing.pkg_state table","rationale":"PACKAGE split + state store","risk":"med"}]',
   plan_items='[{"path":"db/pkg_billing.pkb","language":"sql","obj_type":"package_body","scope":"object","level":"green","change":"Split into billing schema procs; NUMBER→numeric; NVL→COALESCE; SYSDATE→now(); DBMS_OUTPUT→RAISE NOTICE","rationale":"Strict PL/pgSQL mapping","risk":"med","est_lines":40,"depends_on":["db/00_schema.sql"],"notes":""}]',
   plan_risks='[{"severity":"high","level":"red","scope":"object","point":"UTL_FILE in proc_export","min_human_step":"Move to plpython3u or external file service"}]',
   plan_heal='{"build":"psql $TMB_TARGET_DSN -f db/_all.sql","test":"psql $TMB_TARGET_DSN -f db/_parity_samples.sql","rounds":3}',
 ),
 dict(id="sqlserver-to-tdsql-pg",
   name="sqlserver-to-tdsql-pg",
   description='This skill should be used when the user asks to "migrate SQL Server to TDSQL", "convert T-SQL to PL/pgSQL", "move SQL Server stored procedures to TencentDB PostgreSQL", or mentions SQL Server T-SQL with a TDSQL for PostgreSQL target. Medium conversion -- @var/GETDATE/ISNULL/TOP/PRINT/TRY-CATCH/temp-table mappings.',
   target="TDSQL for PostgreSQL", domain_guide=SQL, scope="[object, application]", intensity="medium",
   languages="[sql]", domain_file="sql.md",
   purpose="Migrate SQL Server T-SQL stored procedures, functions, and triggers to TDSQL for PostgreSQL. Medium conversion via the T-SQL → PL/pgSQL mapping.",
   when_to_use="- SQL Server T-SQL codebase → TDSQL PG.",
   procedure_note="The full mapping is in `../../domains/sql.md` (Section C); recipe specifics in `references/details.md`.",
   assess="scan .sql files; grade T-SQL constructs blue/green/red.",
   plan="emit plan.json; list per-object T-SQL→PG changes.",
   transform="apply Section C mapping per object by level.",
   heal="feed psql/pglast errors back; never revert to T-SQL syntax.",
   report="blue/green/red counts.",
   verification="Run `scripts/verify.py <output-dir>` -- `sqlfluff --dialect postgres`, `pglast`, optional `psql -f` against `TMB_TARGET_DSN`. Parity + DTS in `references/details.md`.",
   details_blurb="grading, build & test, red-flag items.",
   verify_blurb="static + dynamic verification runner.",
   domain_ref="full Section C T-SQL → PL/pgSQL mapping table.",
   dialect="postgres", pg_parse="True", pgnote="", pgnote2="",
   target_detail="TDSQL for PostgreSQL (PostgreSQL mode). Standard PL/pgSQL target.",
   grading="Blue = constructs identical in both (rare); Green = the Section C mapping table (`@var`→`var`, `GETDATE`→`now()`, `ISNULL`→`COALESCE`, `TOP n`→`LIMIT n`, `PRINT`→`RAISE NOTICE`, `#tmp`→`CREATE TEMP TABLE`, `BEGIN TRY/CATCH`→`EXCEPTION`, `RAISERROR`→`RAISE`, `CONVERT`→`::cast`, `NEWID()`→`gen_random_uuid()`, `APPLY`→`LATERAL`, output params→`OUT`, `BEGIN TRAN`→`BEGIN`); Red = DDL/index/partition differences, `MERGE` nuances, INSTEAD OF triggers, linked servers / SQL Agent jobs, cross-session global temp (`##gtmp`).",
   build_test="`psql <dsn> -f <file>` compile; static `sqlfluff --dialect postgres` + `pglast`; parity SQL Server vs TDSQL PG; Tencent DTS data verification.",
   red_table="| DDL/index/partition differences | redesign for PG |\n| `MERGE` semantic nuances | rewrite as INSERT ... ON CONFLICT |\n| INSTEAD OF triggers | rewrite as BEFORE/AFTER triggers |\n| linked servers / SQL Agent jobs | foreign-data wrapper / pg_cron |",
   uncertain="`-- tmb-uncertain: <reason>`",
   plan_recipe="sqlserver-to-tdsql-pg", plan_target="TDSQL PG",
   plan_strategy="Map T-SQL constructs to PL/pgSQL per Section C; escalate DDL/INSTEAD OF/linked-server to red.",
   plan_build='[]',
   plan_items='[{"path":"db/proc_report.sql","language":"sql","obj_type":"procedure","scope":"object","level":"green","change":"@x→x; GETDATE()→now(); ISNULL→COALESCE; TOP n→LIMIT n; PRINT→RAISE NOTICE; #tmp→CREATE TEMP TABLE; BEGIN TRY/CATCH→EXCEPTION","rationale":"T-SQL → PL/pgSQL mapping","risk":"med","est_lines":25,"depends_on":[],"notes":""}]',
   plan_risks='[{"severity":"med","level":"red","scope":"object","point":"INSTEAD OF INSERT trigger on v_orders","min_human_step":"Rewrite as BEFORE INSERT trigger on base table"}]',
   plan_heal='{"build":"psql $TMB_TARGET_DSN -f db/_all.sql","test":"psql $TMB_TARGET_DSN -f db/_parity_samples.sql","rounds":3}',
 ),
 dict(id="mysql-to-tdsql-pg",
   name="mysql-to-tdsql-pg",
   description='This skill should be used when the user asks to "migrate MySQL to TDSQL", "convert MySQL stored procedures to PostgreSQL", "move MySQL to TencentDB PostgreSQL", or mentions MySQL procedures/functions with a TDSQL for PostgreSQL target. Medium conversion -- DELIMITER/IFNULL/DATE_FORMAT/GROUP_CONCAT/backtick mappings.',
   target="TDSQL for PostgreSQL", domain_guide=SQL, scope="[object, application]", intensity="medium",
   languages="[sql]", domain_file="sql.md",
   purpose="Migrate MySQL stored procedures, functions, and triggers to TDSQL for PostgreSQL. Medium conversion via the MySQL → PL/pgSQL mapping.",
   when_to_use="- MySQL stored procedures/functions/triggers → TDSQL PG.",
   procedure_note="The full mapping is in `../../domains/sql.md` (Section E); recipe specifics in `references/details.md`.",
   assess="scan .sql files; grade MySQL constructs blue/green/red.",
   plan="emit plan.json; list per-object MySQL→PG changes.",
   transform="apply Section E mapping per object by level.",
   heal="feed psql/pglast errors back; never revert to MySQL syntax.",
   report="blue/green/red counts.",
   verification="Run `scripts/verify.py <output-dir>` -- `sqlfluff --dialect postgres`, `pglast`, optional `psql -f` against `TMB_TARGET_DSN`. Parity + DTS in `references/details.md`.",
   details_blurb="grading, build & test, red-flag items.",
   verify_blurb="static + dynamic verification runner.",
   domain_ref="full Section E MySQL → PL/pgSQL mapping list.",
   dialect="postgres", pg_parse="True", pgnote="", pgnote2="",
   target_detail="TDSQL for PostgreSQL (PostgreSQL mode). Standard PL/pgSQL target.",
   grading="Blue = plain ANSI SQL shared by both; Green = Section E mapping (drop `DELIMITER`; drop `@` from proc vars; `IFNULL`→`COALESCE`; `DATE_FORMAT`→`to_char`; `FROM_UNIXTIME`→`to_timestamp`; `GROUP_CONCAT`→`string_agg`; `AUTO_INCREMENT`→`SERIAL`/`IDENTITY`; backticks→double quotes; `ON DUPLICATE KEY UPDATE`→`ON CONFLICT DO UPDATE`; `LIMIT m,n`→`LIMIT n OFFSET m`; `&&`/`||`→`AND`/`OR`); Red = MySQL-specific features with no PG equivalent; stored functions with side effects.",
   build_test="`psql <dsn> -f <file>` compile; static `sqlfluff --dialect postgres` + `pglast`; parity MySQL vs TDSQL PG; Tencent DTS data verification.",
   red_table="| MySQL-specific features (no PG equiv) | rewrite or escalate |\n| stored functions with side effects | convert to procedures |",
   uncertain="`-- tmb-uncertain: <reason>`",
   plan_recipe="mysql-to-tdsql-pg", plan_target="TDSQL PG",
   plan_strategy="Map MySQL constructs to PL/pgSQL per Section E; escalate MySQL-specific features to red.",
   plan_build='[]',
   plan_items='[{"path":"db/proc_settle.sql","language":"sql","obj_type":"procedure","scope":"object","level":"green","change":"drop DELIMITER; drop @ from vars; IFNULL→COALESCE; DATE_FORMAT→to_char; GROUP_CONCAT→string_agg; backticks→double quotes; ON DUPLICATE KEY UPDATE→ON CONFLICT DO UPDATE","rationale":"MySQL → PL/pgSQL mapping","risk":"med","est_lines":18,"depends_on":[],"notes":""}]',
   plan_risks='[{"severity":"med","level":"red","scope":"object","point":"fn_calc with side effects (writes a log table)","min_human_step":"Convert to a procedure; tmb preserves + tmb-uncertain"}]',
   plan_heal='{"build":"psql $TMB_TARGET_DSN -f db/_all.sql","test":"psql $TMB_TARGET_DSN -f db/_parity_samples.sql","rounds":3}',
 ),
 dict(id="mysql-to-tencentdb-mysql",
   name="mysql-to-tencentdb-mysql",
   description='This skill should be used when the user asks to "migrate MySQL to TencentDB", "move MySQL to TDSQL for MySQL", or mentions MySQL with a TencentDB for MySQL / TDSQL for MySQL target. Light conversion -- same dialect, only SQL_MODE/reserved-word/shard-key constraints.',
   target="TencentDB for MySQL / TDSQL for MySQL", domain_guide=SQL, scope="[object, application]", intensity="light",
   languages="[sql]", domain_file="sql.md",
   purpose="Migrate MySQL stored procedures, functions, and triggers to TencentDB for MySQL / TDSQL for MySQL. Same dialect -- mostly verbatim, only SQL_MODE/reserved-word/charset/shard-key constraints.",
   when_to_use="- MySQL → TencentDB for MySQL or TDSQL for MySQL (stay on a MySQL-compatible target).",
   procedure_note="Recipe specifics in `references/details.md`; full notes in `../../domains/sql.md` (Section D).",
   assess="scan .sql files; most objects blue; flag SQL_MODE/reserved-word/shard-key items.",
   plan="emit plan.json; build_changes for any SQL_MODE/charset tweaks.",
   transform="blue = verbatim; green = SQL_MODE/reserved-word/charset fixes; red = shard-key/auto-increment constraints that break logic.",
   heal="feed mysql/psql errors back; minimal.",
   report="blue/green/red counts.",
   verification="Run `scripts/verify.py <output-dir>` -- `sqlfluff --dialect mysql`; optional trial-compile via `TMB_TARGET_DSN`. Parity + DTS in `references/details.md`.",
   details_blurb="grading, build & test, red-flag items.",
   verify_blurb="static + dynamic verification runner (MySQL dialect).",
   domain_ref="Section D (MySQL → TencentDB for MySQL) notes.",
   dialect="mysql", pg_parse="False", pgnote="", pgnote2=" (skipped: pglast is PG-only)",
   target_detail="TencentDB for MySQL or TDSQL for MySQL (MySQL-compatible). Connect via the TencentDB endpoint/credentials.",
   grading="Blue = most MySQL objects (same dialect); Green = SQL_MODE-incompatible items, reserved words needing quoting, character-set declarations; Red = TDSQL-distributed auto-increment/shard-key constraints that break existing logic, features relying on unsupported SQL_MODE.",
   build_test="Trial-compile on TencentDB for MySQL (`mysql < <file>` or `psql`-equivalent); static `sqlfluff --dialect mysql`; parity MySQL vs TencentDB; Tencent DTS data verification.",
   red_table="| shard-key / auto-increment constraints | redesign distribution key |\n| unsupported SQL_MODE behavior | adjust SQL_MODE or rewrite |",
   uncertain="`-- tmb-uncertain: <reason>`",
   plan_recipe="mysql-to-tencentdb-mysql", plan_target="TencentDB for MySQL",
   plan_strategy="Keep verbatim; fix only SQL_MODE/reserved-word/charset; flag shard-key constraints red.",
   plan_build='[{"file":"db/00_set_mode.sql","change":"SET sql_mode = ...; align charset to utf8mb4","rationale":"SQL_MODE/charset alignment","risk":"low"}]',
   plan_items='[{"path":"db/proc_settle.sql","language":"sql","obj_type":"procedure","scope":"object","level":"blue","change":"Keep verbatim; verify on TencentDB for MySQL","rationale":"Same dialect","risk":"low","est_lines":0,"depends_on":["db/00_set_mode.sql"],"notes":""}]',
   plan_risks='[{"severity":"med","level":"red","scope":"object","point":"auto-increment on a TDSQL shard-key table","min_human_step":"Redesign distribution key; tmb preserves + tmb-uncertain"}]',
   plan_heal='{"build":"mysql $TMB_TARGET_DSN < db/_all.sql","test":"mysql $TMB_TARGET_DSN < db/_parity_samples.sql","rounds":2}',
 ),
 dict(id="sql-modernize-tencent",
   name="sql-modernize-tencent",
   description='This skill should be used when the user asks to "modernize SQL on TencentDB", "refactor stored procedures", "replace cursor loops with set-based SQL", "add exception handling to procedures", or wants within-dialect SQL cleanup on an existing TencentDB target (TDSQL PG / TDSQL-C / TencentDB for MySQL) without changing dialect.',
   target="same TencentDB dialect", domain_guide=SQL, scope="[object, application]", intensity="medium",
   languages="[sql]", domain_file="sql.md",
   purpose="Modernize SQL/stored procedures within a TencentDB dialect -- cursor loops to set-based, deprecated functions, exception handling, naming, bound dynamic SQL. No dialect change.",
   when_to_use="- Legacy SQL on an existing TencentDB target needing cleanup/performance/safety work, no dialect change.",
   procedure_note="Refactor list in `../../domains/sql.md` (Section F); specifics in `references/details.md`.",
   assess="scan for row-by-row cursor loops, deprecated functions, missing EXCEPTION handlers, dynamic SQL without binds.",
   plan="emit plan.json; list per-object refactors.",
   transform="apply Section F refactors per object by level.",
   heal="feed psql/sqlfluff errors back; preserve behavior.",
   report="blue/green/red counts + behavior-parity result.",
   verification="Run `scripts/verify.py <output-dir>` -- `sqlfluff --dialect postgres` (default; override for MySQL targets), `pglast`, optional `psql -f` against `TMB_TARGET_DSN`. Behavior parity before/after in `references/details.md`.",
   details_blurb="refactor list, build & test, red-flag items.",
   verify_blurb="static + dynamic verification runner.",
   domain_ref="Section F within-dialect refactor list.",
   dialect="postgres", pg_parse="True", pgnote="", pgnote2="",
   target_detail="The existing TencentDB target (TDSQL PG / TDSQL-C / TencentDB for MySQL). Default static dialect is postgres; set `--dialect` / edit the script for MySQL targets.",
   grading="Blue = already-modern SQL; Green = Section F refactors (cursor loops → set-based `UPDATE/DELETE ... WHERE`; deprecated functions → modern equivalents; add `EXCEPTION` handling; snake_case naming; bound dynamic SQL via `format()`/`USING`); Red = side-effecting cursor loops that cannot be safely set-converted, dynamic SQL whose bind structure is unclear.",
   build_test="Trial-compile on the target TencentDB; static lint; **behavior parity** -- same outputs before and after the refactor (the primary gate for this recipe).",
   red_table="| side-effecting cursor loops | keep loop, add EXCEPTION |\n| opaque dynamic SQL | bind with format()/USING after manual review |",
   uncertain="`-- tmb-uncertain: <reason>`",
   plan_recipe="sql-modernize-tencent", plan_target="same TencentDB dialect",
   plan_strategy="Set-based refactors + exception handling + bound dynamic SQL; preserve behavior.",
   plan_build='[]',
   plan_items='[{"path":"db/proc_settle.sql","language":"sql","obj_type":"procedure","scope":"object","level":"green","change":"row-by-row cursor loop → single UPDATE ... WHERE; add EXCEPTION WHEN OTHERS; dynamic SQL → format()+USING","rationale":"Section F modernization","risk":"med","est_lines":20,"depends_on":[],"notes":"verify behavior parity"}]',
   plan_risks='[{"severity":"med","level":"red","scope":"object","point":"cursor loop sends notifications per row (side effect)","min_human_step":"Keep loop; add batched notification; tmb preserves + tmb-uncertain"}]',
   plan_heal='{"build":"psql $TMB_TARGET_DSN -f db/_all.sql","test":"psql $TMB_TARGET_DSN -f db/_parity_samples.sql","rounds":2}',
 ),
 # ---- code skills ----
 dict(id="aws-sdk-to-tencent",
   name="aws-sdk-to-tencent",
   description='This skill should be used when the user asks to "migrate AWS to Tencent Cloud", "replace boto3 with COS", "convert AWS SDK to Tencent Cloud SDK", "move an AWS app onto Tencent Cloud", or mentions AWS SDKs (boto3 / aws-java-sdk / aws-cpp-sdk / aws-sdk-go / @aws-sdk / AWSSDK / aws-sdk-php / aws-sdk-ruby) with a Tencent Cloud target. It replaces every AWS SDK call with its Tencent Cloud equivalent and retargets databases to TencentDB; output must contain zero AWS SDK references.',
   target="Tencent Cloud SDK + TencentDB", domain_guide=CODE, scope="[application]", intensity="medium",
   languages="[java, python, cpp, go, javascript, csharp, php, ruby]", domain_file="{java,python,cpp,go,javascript,csharp,php,ruby}.md",
   purpose="Migrate application code (Java/Python/C++/Go/JS/C#/PHP/Ruby) from AWS SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. S3→COS, SQS/SNS→CMQ, Kinesis→CKafka, SES→SES, SMS→SMS, RDS/Aurora→TencentDB, IAM/STS→CAM/STS, EC2→CVM, ELB→CLB, CloudWatch→Monitor, CloudFront→CDN, Route53→DNSPod.",
   when_to_use="- An application calling AWS services moving to Tencent Cloud.",
   procedure_note="The CLI injects the matching `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` per file language. Full mappings + Tencent SDK usage references are in those guides; recipe specifics in `references/details.md`.",
   assess="scan for AWS SDK imports/calls (boto3, com.amazonaws, software.amazon.awssdk, aws-cpp-sdk, github.com/aws/aws-sdk-go, @aws-sdk, AWSSDK., aws/aws-sdk-php, aws-sdk-s3) + Oracle/MySQL drivers; grade blue/green/red.",
   plan="emit plan.json; build_changes for pom.xml/requirements.txt/CMakeLists.txt + connection config (application.yml/.env/settings.py); items per file.",
   transform="replace every AWS SDK call with its Tencent Cloud equivalent per the domain guide's SDK usage reference; **zero residual AWS SDK** in output.",
   heal="feed build errors back; never revert to the AWS SDK to clear an error.",
   report="blue/green/red counts + residual source-SDK scan result (target 0).",
   verification="Run `scripts/verify.py <output-dir>` -- residual source-SDK hard gate (boto3/botocore/com.amazonaws/software.amazon.awssdk/aws-cpp-sdk/oracle.jdbc/cx_Oracle/oracledb). Target: 0 hits. COS STS + TencentDB connectivity in `references/details.md`.",
   details_blurb="per-language mappings, build & test, red-flag items.",
   verify_blurb="residual source-SDK hard-gate scanner.",
   domain_ref="AWS→Tencent mapping tables + Tencent SDK usage references (java/python/cpp/go/javascript/csharp/php/ruby).",
   dialect="postgres", pg_parse="True",
   target_detail="Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK / `github.com/tencentyun/cos-go-sdk-v5` / `cos-nodejs-sdk-v5` / `Tencent.QCloud.Cos.Sdk` / `qcloud/cos-sdk-v5`; others via `tencentcloud-sdk-{java,python,cpp,go,javascript,csharp,php,ruby}`) + TencentDB (Oracle → TDSQL PG via `org.postgresql`/TDSQL PG Connector). Region `ap-*`; credentials `SecretId`/`SecretKey` (env `TENCENTCLOUD_SECRET_ID/KEY`).",
   grading='''### Blue (keep verbatim / URL-only)
- MySQL JDBC → TencentDB for MySQL — connection URL change only.

### Green (auto-convert)
- S3 → COS (`COSClient`)
- SQS / SNS → CMQ
- Kinesis → CKafka
- SES → SES; SMS → SMS
- RDS / Aurora → TencentDB
- IAM / STS → CAM / STS
- EC2 → CVM; ELB → CLB
- CloudWatch → Monitor; CloudFront → CDN; Route53 → DNSPod
- Oracle JDBC → TDSQL PG

### Red (manual — preserve + `tmb-uncertain`)
- DynamoDB → TcaplusDB — data-model gap (simple KV → Redis)
- Lambda → SCF — handler/trigger rewrite
- no Tencent equivalent — keep behind flag
- no C++ SDK for a product — HTTP API wrapper or move to Java/Python''',
   build_test="Build per language (`mvn -q compile` / `python -m compileall -q` / `cmake --build` / `go build ./...`); COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.",
   red_table="| DynamoDB → TcaplusDB | data-model gap; manual review (simple KV → Redis) |\n| Lambda → SCF | handler/trigger rewrite |\n| no Tencent equivalent | keep behind flag + tmb-uncertain |\n| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |",
   uncertain="`// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby)",
   plan_recipe="aws-sdk-to-tencent", plan_target="Tencent Cloud SDK + TencentDB",
   plan_strategy="Switch deps + connection config first, then rewrite calls per file; zero residual AWS SDK.",
   plan_build='[{"file":"pom.xml","change":"remove aws-java-sdk-s3; add com.qcloud:cos_api; ojdbc → org.postgresql:postgresql","rationale":"SDK + DB driver switch","risk":"med"},{"file":"src/main/resources/application.yml","change":"datasource.url → jdbc:postgresql://<host>:<port>/db; driver → org.postgresql.Driver; dialect → PostgreSQLDialect","rationale":"DB retarget","risk":"med"},{"file":".env","change":"add TENCENTCLOUD_SECRET_ID/SECRET_KEY; COS endpoint+region ap-guangzhou","rationale":"Tencent credentials + COS config","risk":"low"}]',
   plan_items='[{"path":"src/main/java/com/x/S3Uploader.java","language":"java","obj_type":"file","scope":"application","level":"green","change":"AmazonS3 → COSClient; putObject/getObject; region ap-guangzhou; SecretId/SecretKey","rationale":"S3 → COS","risk":"low","est_lines":18,"depends_on":["pom.xml",".env"],"notes":""}]',
   plan_risks='[{"severity":"high","level":"red","scope":"application","point":"DynamoDB client in UserRepository (→ TcaplusDB)","min_human_step":"Review data model; map to TcaplusDB or Redis; tmb preserves + tmb-uncertain"}]',
   plan_heal='{"build":"mvn -q compile","test":"mvn test","rounds":3}',
 ),
 dict(id="aliyun-sdk-to-tencent",
   name="aliyun-sdk-to-tencent",
   description='This skill should be used when the user asks to "migrate Alibaba Cloud to Tencent Cloud", "replace oss2 with COS", "convert Aliyun SDK to Tencent Cloud SDK", "move an Alibaba-Cloud app onto Tencent Cloud", or mentions Alibaba Cloud SDKs (oss2 / aliyun-sdk / aliyun-java-sdk / aliyun-oss-go-sdk / ali-oss / Aliyun.OSS / aliyuncs-oss-php / aliyun-oss gem) with a Tencent Cloud target. It replaces every Alibaba SDK call with its Tencent Cloud equivalent and retargets databases to TencentDB; output must contain zero Alibaba SDK references.',
   target="Tencent Cloud SDK + TencentDB", domain_guide=CODE, scope="[application]", intensity="medium",
   languages="[java, python, cpp, go, javascript, csharp, php, ruby]", domain_file="{java,python,cpp,go,javascript,csharp,php,ruby}.md",
   purpose="Migrate application code (Java/Python/C++/Go/JS/C#/PHP/Ruby) from Alibaba Cloud SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. OSS→COS, MQ(RocketMQ)→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM, STS→STS. Same shape as the AWS recipe, sourced from Alibaba Cloud.",
   when_to_use="- An application calling Alibaba Cloud services (`oss2` / `aliyun-sdk-*` / Alibaba C++ SDK) moving to Tencent Cloud.",
   procedure_note="The CLI injects the matching `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` per file language. Mappings + Tencent SDK usage references are in those guides; specifics in `references/details.md`.",
   assess="scan for Alibaba SDK imports/calls (oss2, com.aliyun, aliyun-python-sdk, Alibaba C++ SDK, aliyun-oss-go-sdk, ali-oss, Aliyun.OSS, aliyuncs/oss-sdk-php, aliyun-oss) + Oracle/MySQL drivers; grade blue/green/red.",
   plan="emit plan.json; build_changes for pom.xml/requirements.txt/CMakeLists.txt + connection config; items per file.",
   transform="replace every Alibaba SDK call with its Tencent Cloud equivalent; **zero residual Alibaba SDK** in output.",
   heal="feed build errors back; never revert to the Alibaba SDK to clear an error.",
   report="blue/green/red counts + residual source-SDK scan result (target 0).",
   verification="Run `scripts/verify.py <output-dir>` -- residual source-SDK hard gate (oss2/com.aliyun/aliyun-python-sdk/Alibaba C++ SDK/oracle.jdbc/cx_Oracle/oracledb). Target: 0 hits. COS STS + TencentDB connectivity in `references/details.md`.",
   details_blurb="per-language mappings, build & test, red-flag items.",
   verify_blurb="residual source-SDK hard-gate scanner.",
   domain_ref="Alibaba→Tencent mapping tables + Tencent SDK usage references (java/python/cpp/go/javascript/csharp/php/ruby).",
   dialect="postgres", pg_parse="True",
   target_detail="Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK / `github.com/tencentyun/cos-go-sdk-v5` / `cos-nodejs-sdk-v5` / `Tencent.QCloud.Cos.Sdk` / `qcloud/cos-sdk-v5`; others via `tencentcloud-sdk-{java,python,cpp,go,javascript,csharp,php,ruby}`) + TencentDB. Region `cn-hangzhou`/... → `ap-*`; credentials `SecretId`/`SecretKey`.",
   grading='''### Blue (keep verbatim / connection-only)
- MySQL → TencentDB for MySQL — connection change only.

### Green (auto-convert)
- OSS → COS
- Alibaba MQ (RocketMQ) → CKafka / CMQ
- FC → SCF
- RDS → TencentDB
- RAM → CAM; STS → STS
- Oracle JDBC → TDSQL PG

### Red (manual — preserve + `tmb-uncertain`)
- FC → SCF — handler/trigger rewrite
- no Tencent equivalent — keep behind flag
- no C++ SDK for a product — HTTP API wrapper or move to Java/Python''',
   build_test="Build per language; COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.",
   red_table="| FC → SCF | handler/trigger rewrite |\n| no Tencent equivalent | keep behind flag + tmb-uncertain |\n| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |",
   uncertain="`// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby)",
   plan_recipe="aliyun-sdk-to-tencent", plan_target="Tencent Cloud SDK + TencentDB",
   plan_strategy="Switch deps + connection config first, then rewrite calls per file; zero residual Alibaba SDK.",
   plan_build='[{"file":"requirements.txt","change":"remove oss2/aliyun-python-sdk-core; add cos-python-sdk-v5 + tencentcloud-sdk-python-cdb","rationale":"SDK switch","risk":"med"},{"file":"src/config.py","change":"oss endpoint/region cn-hangzhou → COS endpoint/region ap-guangzhou; credentials → SecretId/SecretKey","rationale":"retarget","risk":"low"}]',
   plan_items='[{"path":"src/uploader.py","language":"python","obj_type":"file","scope":"application","level":"green","change":"oss2.Bucket → CosS3Client; put_object/get_object; region ap-guangzhou; SecretId/SecretKey","rationale":"OSS → COS","risk":"low","est_lines":14,"depends_on":["requirements.txt","src/config.py"],"notes":""}]',
   plan_risks='[{"severity":"high","level":"red","scope":"application","point":"FC handler in handler.py (→ SCF)","min_human_step":"Rewrite SCF handler/event signature; tmb preserves + tmb-uncertain"}]',
   plan_heal='{"build":"python -m compileall -q .","test":"pytest -q","rounds":3}',
 ),
 dict(id="onprem-to-tencent",
   name="onprem-to-tencent",
   description='This skill should be used when the user asks to "re-platform onto Tencent Cloud", "move self-hosted middleware to managed services", "migrate on-prem to TencentDB/CKafka/COS", or mentions self-hosted MySQL/PG/Kafka/Redis/ES/object-store with a Tencent Cloud managed-service target. Mostly endpoint/credentials retarget with the existing client lib; SDK swap only for COS and control-plane.',
   target="Tencent Cloud managed services + TencentDB", domain_guide=CODE, scope="[application]", intensity="light",
   languages="[java, python, cpp, go, javascript, csharp, php, ruby]", domain_file="{java,python,cpp,go,javascript,csharp,php,ruby}.md",
   purpose="Re-platform a self-hosted middleware application onto Tencent Cloud managed services. Data-plane client libs usually stay the same -- only endpoint/credentials/region retarget. Swap to a Tencent SDK only for COS and control-plane.",
   when_to_use="- An on-prem app using self-hosted middleware (MySQL/PG/Kafka/Redis/ES/object store/LB/CDN) moving to Tencent Cloud managed services.",
   procedure_note="The CLI injects the matching `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` per file language. Each guide has an `onprem-to-tencent` mapping table; specifics in `references/details.md`.",
   assess="scan for self-hosted connection endpoints/hosts + middleware clients; grade blue/green/red.",
   plan="emit plan.json; connection retarget goes in build_changes (application.yml/.env/settings.py/CMake config), not items; COS SDK swap as items.",
   transform="retarget endpoints/credentials/region to Tencent managed services; swap to COS SDK where object storage is used; keep other client libs.",
   heal="feed connectivity/build errors back; never point back at self-hosted hosts.",
   report="blue/green/red counts + self-hosted-endpoint scan (config should have none left).",
   verification="Run `scripts/verify.py <output-dir>` -- scans config for leftover self-hosted endpoints (localhost/127.0.0.1/10.*/192.168.*/172.16-31.*) and confirms Tencent region/credentials present. Connectivity tests in `references/details.md`.",
   details_blurb="self-hosted → managed mapping, build & test, red-flag items.",
   verify_blurb="self-hosted-endpoint + Tencent-config scanner.",
   domain_ref="onprem-to-tencent mapping tables (java/python/cpp/go/javascript/csharp/php/ruby).",
   dialect="postgres", pg_parse="True",
   target_detail='''Tencent Cloud managed services. Data-plane client libs usually stay the same -- only endpoint/credentials/region retarget; swap to a Tencent SDK only for COS and control-plane.

### Self-hosted → managed mapping (cross-language)

| Self-hosted | Tencent managed | what changes |
|---|---|---|
| MySQL / PG | TencentDB for MySQL / TDSQL PG | connection URL/creds/region; client lib unchanged |
| Kafka | CKafka | bootstrap endpoints + SASL; kafka-clients/kafka-python/librdkafka unchanged |
| Redis (standalone / sentinel / cluster) | TencentDB for Redis | host:port/creds; jedis/lettuce/redis-py unchanged; drop sentinel/cluster discovery → single host:port |
| Elasticsearch | Tencent Cloud ES | endpoint; ES client unchanged |
| RabbitMQ | TDMQ for RabbitMQ | host/vhost/user/password; amqp client unchanged |
| MongoDB | TencentDB for MongoDB | connection string; driver unchanged |
| Memcached | TencentDB for Redis | switch spymemcached → jedis/lettuce/redis-py (cache API swap) |
| Solr | Tencent Cloud ES | switch solrj → ES client; index mapping |
| ClickHouse | TencentCloud ClickHouse | host/port/creds; clickhouse-jdbc unchanged |
| object store / MinIO / S3-compatible | COS | SDK swap to cos SDK + bucket/region |
| NFS / local-disk file store | COS / CFS | file IO → cos SDK; small hot files keep local + CFS |
| ZooKeeper / Consul / Nacos | TSE / keep on TKE | registry endpoint retarget; curator/consul/nacos unchanged |
| Logstash / Kibana | CLS / Tencent Cloud ES | shipper output → CLS |
| Prometheus / Grafana | TMP + Grafana | remote-write endpoint → TMP |
| self-hosted SMS / mail relay | SMS / SES | switch gateway → tencentcloudapi.sms/ses |
| cron / Quartz | SCF timer / TKE CronJob | deployment-level; keep scheduler code |

Per-language client-lib names and the COS SDK swap code are in `../../domains/<lang>.md`.

### Retarget rules (important)

- **No self-hosted fallback default.** Never keep a self-hosted host as a fallback (`getOrDefault("DB_HOST", "localhost")`) -- the migration gate fails on any literal self-hosted endpoint. Use a `<tencentdb-host>` placeholder or require the env var.
- **Inline-literal rule.** If endpoint/credentials are hardcoded inline in a source file (`new Jedis("localhost")`, `p.put("bootstrap.servers", "localhost:9092")`, `jdbc:...@127.0.0.1:1521`), edit THAT inline literal in place to the Tencent endpoint + auth and emit a `green` item on that source file. Do NOT mark it `blue`/"keep verbatim", and do NOT invent a new `application.yml`/`.env`/`kafka.properties` that doesn't exist in source -- the engine drops `build_changes` for non-existent files, so such a retarget silently never happens. `blue`/"keep verbatim" applies only to files with no inline self-hosted endpoint/credential literal.''',
   grading="Blue = middleware whose client lib + behavior are unchanged (Kafka/Redis/ES → just re-point); Green = endpoint/credential/region retarget, COS SDK swap, Oracle/MySQL → TencentDB connection change; Red = self-hosted features with no managed equivalent, custom middleware behavior not supported by the managed service.",
   build_test="Build per language; connectivity tests to each managed service (CKafka, Redis, TencentDB, COS STS round-trip); behavior parity vs the self-hosted baseline.",
   red_table="| self-hosted feature with no managed equivalent | keep on self-hosted or redesign |\n| custom middleware behavior unsupported by managed service | redesign or keep custom |",
   uncertain="`// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby)",
   plan_recipe="onprem-to-tencent", plan_target="Tencent Cloud managed services + TencentDB",
   plan_strategy="Retarget connection config to managed services in build_changes; swap to COS SDK where needed; keep other client libs.",
   plan_build='[{"file":"src/main/resources/application.yml","change":"datasource.url → jdbc:postgresql://<tdsql-pg-host>:<port>/db; redis host → TencentDB for Redis host; kafka bootstrap → CKafka endpoints + SASL","rationale":"managed-service retarget","risk":"med"},{"file":".env","change":"add TENCENTCLOUD_SECRET_ID/SECRET_KEY; COS endpoint+region ap-guangzhou","rationale":"Tencent credentials + COS config","risk":"low"}]',
   plan_items='[{"path":"src/main/java/com/x/FileStore.java","language":"java","obj_type":"file","scope":"application","level":"green","change":"self-hosted NFS/file client → COS COSClient; putObject/getObject; region ap-guangzhou","rationale":"object store → COS SDK swap","risk":"med","est_lines":22,"depends_on":[".env"],"notes":""},{"path":"src/main/java/com/x/Repo.java","language":"java","obj_type":"file","scope":"application","level":"blue","change":"Keep JDBC client; only connection URL/creds change (in application.yml)","rationale":"client lib unchanged","risk":"low","est_lines":0,"depends_on":["src/main/resources/application.yml"],"notes":""}]',
   plan_risks='[{"severity":"med","level":"red","scope":"application","point":"self-hosted Kafka custom interceptor not supported by CKafka","min_human_step":"Redesign or keep interceptor logic in-app; tmb preserves + tmb-uncertain"}]',
   plan_heal='{"build":"mvn -q compile","test":"mvn test","rounds":2}',
 ),
 dict(id="gcp-sdk-to-tencent",
   name="gcp-sdk-to-tencent",
   description='This skill should be used when the user asks to "migrate GCP to Tencent Cloud", "replace google-cloud with COS", "convert GCP SDK to Tencent Cloud SDK", "move a Google Cloud app onto Tencent Cloud", or mentions GCP SDKs (google-cloud-storage / google-cloud-pubsub / google-cloud-compute / google-cloud-cpp / cloud.google.com/go / @google-cloud / Google.Cloud / google/cloud-storage / google-cloud-storage gem) with a Tencent Cloud target. It replaces every GCP SDK call with its Tencent Cloud equivalent and retargets databases to TencentDB; output must contain zero GCP SDK references.',
   target="Tencent Cloud SDK + TencentDB", domain_guide=CODE, scope="[application]", intensity="medium",
   languages="[java, python, cpp, go, javascript, csharp, php, ruby]", domain_file="{java,python,cpp,go,javascript,csharp,php,ruby}.md",
   purpose="Migrate application code (Java/Python/C++/Go/JS/C#/PHP/Ruby) from Google Cloud SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. Cloud Storage→COS, Pub/Sub→CMQ/CKafka, Cloud Functions→SCF, Cloud SQL→TencentDB, Firestore→TcaplusDB, BigQuery→CDW, IAM→CAM, Compute Engine→CVM, Cloud Load Balancing→CLB, Cloud CDN→CDN, Cloud DNS→DNSPod.",
   when_to_use="- An application calling GCP services moving to Tencent Cloud.",
   procedure_note="The CLI injects the matching `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` per file language. Each guide has a `GCP source mappings` table + Tencent SDK usage references; specifics in `references/details.md`.",
   assess="scan for GCP SDK imports/calls (com.google.cloud, google.cloud, google-cloud-cpp, cloud.google.com/go, @google-cloud, Google.Cloud, google/cloud-storage, Google::Cloud) + Cloud SQL drivers; grade blue/green/red.",
   plan="emit plan.json; build_changes for pom.xml/requirements.txt/CMakeLists.txt + connection config; items per file.",
   transform="replace every GCP SDK call with its Tencent Cloud equivalent per the domain guide's SDK usage reference; **zero residual GCP SDK** in output.",
   heal="feed build errors back; never revert to the GCP SDK to clear an error.",
   report="blue/green/red counts + residual source-SDK scan result (target 0).",
   verification="Run `scripts/verify.py <output-dir>` -- residual source-SDK hard gate (google.cloud/com.google.cloud/google-cloud-/oracle.jdbc/cx_Oracle/oracledb). Target: 0 hits. COS STS + TencentDB connectivity in `references/details.md`.",
   details_blurb="per-language GCP→Tencent mappings, build & test, red-flag items.",
   verify_blurb="residual source-SDK hard-gate scanner.",
   domain_ref="GCP→Tencent mapping tables + Tencent SDK usage references (java/python/cpp/go/javascript/csharp/php/ruby).",
   dialect="postgres", pg_parse="True",
   target_detail="Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK / `github.com/tencentyun/cos-go-sdk-v5` / `cos-nodejs-sdk-v5` / `Tencent.QCloud.Cos.Sdk` / `qcloud/cos-sdk-v5`; others via `tencentcloud-sdk-{java,python,cpp,go,javascript,csharp,php,ruby}`) + TencentDB (Cloud SQL MySQL/PG → TencentDB for MySQL / TDSQL PG via `org.postgresql`/psycopg/libpqxx). Region `us-central1`/... → `ap-*`; credentials `SecretId`/`SecretKey` (env `TENCENTCLOUD_SECRET_ID/KEY`).",
   grading='''### Blue (keep verbatim / connection-only)
- Cloud SQL MySQL/PG → TencentDB for MySQL / TDSQL PG — connection change only.

### Green (auto-convert)
- Cloud Storage → COS
- Pub/Sub → CMQ / CKafka
- Cloud SQL → TencentDB
- IAM → CAM
- Compute Engine → CVM; Cloud LB → CLB
- Cloud CDN → CDN; Cloud DNS → DNSPod
- Cloud Monitoring → Monitor; Secret Manager → SSM
- Memorystore → TencentDB for Redis

### Red (manual — preserve + `tmb-uncertain`)
- Cloud Functions → SCF — handler/trigger rewrite
- Firestore / Datastore → TcaplusDB — data-model gap (simple KV → Redis)
- BigQuery → CDW/TCHouse — separate data-warehouse migration
- Spanner → TDSQL — data-model redesign
- no Tencent equivalent — keep behind flag
- no C++ SDK for a product — HTTP API wrapper or move to Java/Python''',
   build_test="Build per language; COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.",
   red_table="| Cloud Functions → SCF | handler/trigger rewrite |\n| Firestore/Datastore → TcaplusDB | data-model gap; manual review (simple KV → Redis) |\n| BigQuery → CDW/TCHouse | separate data-warehouse migration |\n| Spanner → TDSQL | data-model redesign |\n| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |",
   uncertain="`// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby)",
   plan_recipe="gcp-sdk-to-tencent", plan_target="Tencent Cloud SDK + TencentDB",
   plan_strategy="Switch deps + connection config first, then rewrite calls per file; zero residual GCP SDK.",
   plan_build='[{"file":"pom.xml","change":"remove google-cloud-storage; add com.qcloud:cos_api; google-cloud-sql-postgres → org.postgresql:postgresql","rationale":"SDK + DB driver switch","risk":"med"},{"file":"src/main/resources/application.yml","change":"datasource.url → jdbc:postgresql://<host>:<port>/db; driver → org.postgresql.Driver","rationale":"DB retarget","risk":"med"},{"file":".env","change":"add TENCENTCLOUD_SECRET_ID/SECRET_KEY; COS endpoint+region ap-guangzhou","rationale":"Tencent credentials + COS config","risk":"low"}]',
   plan_items='[{"path":"src/main/java/com/x/GcsUploader.java","language":"java","obj_type":"file","scope":"application","level":"green","change":"com.google.cloud.storage.Storage → COSClient; putObject/getObject; region ap-guangzhou; SecretId/SecretKey","rationale":"Cloud Storage → COS","risk":"low","est_lines":18,"depends_on":["pom.xml",".env"],"notes":""}]',
   plan_risks='[{"severity":"high","level":"red","scope":"application","point":"Firestore client in UserRepository (→ TcaplusDB)","min_human_step":"Review data model; map to TcaplusDB or Redis; tmb preserves + tmb-uncertain"}]',
   plan_heal='{"build":"mvn -q compile","test":"mvn test","rounds":3}',
 ),
 dict(id="azure-sdk-to-tencent",
   name="azure-sdk-to-tencent",
   description='This skill should be used when the user asks to "migrate Azure to Tencent Cloud", "replace Azure Blob with COS", "convert Azure SDK to Tencent Cloud SDK", "move an Azure app onto Tencent Cloud", or mentions Azure SDKs (azure-storage-blob / azure-identity / azure-mgmt-* / com.azure / azure-sdk-for-go / @azure / Azure.Storage / Azure.Identity / MicrosoftAzure.Storage / azure-storage-blob gem) with a Tencent Cloud target. It replaces every Azure SDK call with its Tencent Cloud equivalent and retargets databases to TencentDB; output must contain zero Azure SDK references.',
   target="Tencent Cloud SDK + TencentDB", domain_guide=CODE, scope="[application]", intensity="medium",
   languages="[java, python, cpp, go, javascript, csharp, php, ruby]", domain_file="{java,python,cpp,go,javascript,csharp,php,ruby}.md",
   purpose="Migrate application code (Java/Python/C++/Go/JS/C#/PHP/Ruby) from Azure SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. Blob Storage→COS, Queue/Service Bus→CMQ, Event Hubs→CKafka, Azure Functions→SCF, Azure SQL→TencentDB, Cosmos DB→TcaplusDB, Entra ID→CAM, VM→CVM, Load Balancer→CLB, CDN→CDN, Azure DNS→DNSPod.",
   when_to_use="- An application calling Azure services moving to Tencent Cloud.",
   procedure_note="The CLI injects the matching `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` per file language. Each guide has an `Azure source mappings` table + Tencent SDK usage references; specifics in `references/details.md`.",
   assess="scan for Azure SDK imports/calls (com.azure, azure.storage, azure.identity, azure-mgmt-, Microsoft.Azure, azure-sdk-for-go, @azure, Azure.Storage, Azure.Identity, MicrosoftAzure.Storage, Azure::Storage) + Azure SQL drivers; grade blue/green/red.",
   plan="emit plan.json; build_changes for pom.xml/requirements.txt/CMakeLists.txt + connection config; items per file.",
   transform="replace every Azure SDK call with its Tencent Cloud equivalent per the domain guide's SDK usage reference; **zero residual Azure SDK** in output.",
   heal="feed build errors back; never revert to the Azure SDK to clear an error.",
   report="blue/green/red counts + residual source-SDK scan result (target 0).",
   verification="Run `scripts/verify.py <output-dir>` -- residual source-SDK hard gate (com.azure/azure.storage/azure.identity/azure-mgmt-/com.microsoft.azure/oracle.jdbc/cx_Oracle/oracledb). Target: 0 hits. COS STS + TencentDB connectivity in `references/details.md`.",
   details_blurb="per-language Azure→Tencent mappings, build & test, red-flag items.",
   verify_blurb="residual source-SDK hard-gate scanner.",
   domain_ref="Azure→Tencent mapping tables + Tencent SDK usage references (java/python/cpp/go/javascript/csharp/php/ruby).",
   dialect="postgres", pg_parse="True",
   target_detail="Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK / `github.com/tencentyun/cos-go-sdk-v5` / `cos-nodejs-sdk-v5` / `Tencent.QCloud.Cos.Sdk` / `qcloud/cos-sdk-v5`; others via `tencentcloud-sdk-{java,python,cpp,go,javascript,csharp,php,ruby}`) + TencentDB (Azure SQL → TencentDB for SQL Server same-dialect, or TDSQL PG with T-SQL→PL/pgSQL; Azure DB for MySQL/PG → TencentDB for MySQL / TDSQL PG). Region `eastus`/... → `ap-*`; credentials `SecretId`/`SecretKey` (env `TENCENTCLOUD_SECRET_ID/KEY`).",
   grading='''### Blue (keep verbatim / connection-only)
- Azure DB for MySQL/PG → TencentDB for MySQL / TDSQL PG — connection change only.

### Green (auto-convert)
- Blob Storage → COS
- Queue / Service Bus → CMQ
- Event Hubs → CKafka
- Azure DB → TencentDB
- VM → CVM; Load Balancer → CLB
- CDN → CDN; Azure DNS → DNSPod
- Azure Monitor → Monitor; Key Vault → SSM
- Redis Cache → TencentDB for Redis

### Red (manual — preserve + `tmb-uncertain`)
- Azure Functions → SCF — handler/trigger rewrite
- Cosmos DB → TcaplusDB — data-model gap (simple KV → Redis)
- Entra ID / AD → CAM — identity model differs; redesign auth
- Azure SQL → TDSQL PG — T-SQL → PL/pgSQL dialect conversion (use `sqlserver-to-tdsql-pg`)
- no Tencent equivalent — keep behind flag
- no C++ SDK for a product — HTTP API wrapper or move to Java/Python''',
   build_test="Build per language; COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.",
   red_table="| Azure Functions → SCF | handler/trigger rewrite |\n| Cosmos DB → TcaplusDB | data-model gap; manual review (simple KV → Redis) |\n| Entra ID / AD → CAM | identity model differs; redesign auth |\n| Azure SQL → TDSQL PG | T-SQL → PL/pgSQL dialect conversion (use sqlserver-to-tdsql-pg skill) |\n| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |",
   uncertain="`// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby)",
   plan_recipe="azure-sdk-to-tencent", plan_target="Tencent Cloud SDK + TencentDB",
   plan_strategy="Switch deps + connection config first, then rewrite calls per file; zero residual Azure SDK.",
   plan_build='[{"file":"pom.xml","change":"remove azure-storage-blob; add com.qcloud:cos_api; mssql-jdbc → org.postgresql:postgresql","rationale":"SDK + DB driver switch","risk":"med"},{"file":"src/main/resources/application.yml","change":"datasource.url → jdbc:postgresql://<host>:<port>/db; driver → org.postgresql.Driver","rationale":"DB retarget","risk":"med"},{"file":".env","change":"add TENCENTCLOUD_SECRET_ID/SECRET_KEY; COS endpoint+region ap-guangzhou","rationale":"Tencent credentials + COS config","risk":"low"}]',
   plan_items='[{"path":"src/main/java/com/x/BlobUploader.java","language":"java","obj_type":"file","scope":"application","level":"green","change":"com.azure.storage.blob.BlobServiceClient → COSClient; putObject/getObject; region ap-guangzhou; SecretId/SecretKey","rationale":"Blob Storage → COS","risk":"low","est_lines":18,"depends_on":["pom.xml",".env"],"notes":""}]',
   plan_risks='[{"severity":"high","level":"red","scope":"application","point":"Cosmos DB client in CartRepository (→ TcaplusDB)","min_human_step":"Review data model; map to TcaplusDB or Redis; tmb preserves + tmb-uncertain"}]',
   plan_heal='{"build":"mvn -q compile","test":"mvn test","rounds":3}',
 ),
 dict(id="lang-modernize",
   name="lang-modernize",
   description='This skill should be used when the user asks to "upgrade Java 8 to 17/21", "migrate Python 2 to 3", "modernize C++ to C++17/20", "modernize Go to 1.21/1.22", "modernize Node.js to 20 / TypeScript strict", "migrate .NET Framework to .NET 8", "upgrade PHP 5 to 8", "upgrade Ruby 2 to 3", "replace javax with jakarta", or wants a language-version upgrade with no cloud migration. It upgrades Java 8/11→17/21 (javax→jakarta, deprecated APIs, JUnit4→5), Python 2→3 (print/exceptions/iteritems/unicode, modern idioms), C++03/11→17/20 (smart pointers, std::array/format, constexpr, enum class), Go 1.16→1.21/1.22 (ioutil→io/os, rand.Seed removal, interface{}→any, generics, slices/maps stdlib), Node.js/TypeScript (callbacks→async/await, var→const/let, Node 14→20, TS strict), .NET Framework→.NET 8 (Web.config→appsettings.json, EF6→EF Core, async/await), PHP 5→8 (mysql_*→mysqli/PDO, typed properties, match, nullsafe), or Ruby 2→3 (keyword-arg separation, frozen strings, pattern matching). Pair with a cloud recipe when also migrating to Tencent Cloud.',
   target="newer language version (same language)", domain_guide=CODE, scope="[application]", intensity="medium",
   languages="[java, python, cpp, go, javascript, csharp, php, ruby]", domain_file="{java,python,cpp,go,javascript,csharp,php,ruby}.md",
   purpose="Upgrade application code language version with no cloud migration. When cloud migration is also in scope, use `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `onprem-to-tencent` instead (those carry language upgrades incidentally where needed).",
   when_to_use="- A language-version upgrade **without** cloud migration.",
   procedure_note="The CLI injects the matching `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` per file language. Each guide has a `Language-version upgrade` section; specifics in `references/details.md`.",
   assess="scan for language-version markers (Java 8 source, Py2 print, C++03/11 idioms, Go ioutil/rand.Seed/interface{}, Scala JavaConverters, Node callbacks/var, .NET Framework Web.config/EF6, PHP 5 mysql_*/ereg, Ruby 2 keyword-args); grade blue/green/red.",
   plan="emit plan.json; build_changes for CMake `CMAKE_CXX_STANDARD 20` / pom `java.version`; items per file.",
   transform="apply the version-upgrade mappings per file by level; preserve behavior.",
   heal="feed build errors back; never revert to the old language construct to clear an error.",
   report="blue/green/red counts + build result.",
   verification="Run `scripts/verify.py <output-dir>` -- runs the per-language build (mvn/compileall/cmake) and reports pass/fail. No source-SDK scan (not a cloud recipe). Behavior parity in `references/details.md`.",
   details_blurb="per-language upgrade mappings, build & test, red-flag items.",
   verify_blurb="per-language build runner.",
   domain_ref="Language-version upgrade sections (java/python/cpp/go/javascript/csharp/php/ruby).",
   dialect="postgres", pg_parse="True",
   target_detail="Newer language version, same language: Java 8/11 → 17/21; Python 2 → 3; C++ 03/11 → 17/20; Go 1.16 → 1.21/1.22; Node.js 14/16 → 20 / TypeScript strict; .NET Framework 4.x → .NET 8; PHP 5 → 8; Ruby 2 → 3; Kotlin 1.x → 2.x; Scala 2.12 → 2.13/3.",
   grading='''### Blue (already modern)
- Code already on the target version with modern idioms.

### Green (auto-convert, per language)
- **Java 8/11 → 17/21**: `javax`→`jakarta`; `new Integer()`→`Integer.valueOf()`; `BigDecimal.ROUND_*`→`RoundingMode`; `sun.misc.BASE64Encoder`→`java.util.Base64`; JUnit4→5; adopt text blocks / `var` / enhanced `switch` / `record`.
- **Python 2 → 3**: `print` stmt→fn; `except E,e`→`except E as e`; `iteritems`/`has_key`→`items`/`in`; `unicode`/`basestring`→`str`; `urllib2`→`urllib.request`; `xrange`→`range`; drop `six`/`__future__`; adopt f-strings / pathlib / dataclasses / type hints / `asyncio.run`.
- **C++ 03/11 → 17/20**: `new`/`delete`→`make_unique`/`make_shared`; C arrays→`std::array`/`vector`; `printf`→`std::format`; macro constants→`constexpr`; `typedef`→`using`; `NULL`→`nullptr`; `auto_ptr`→`unique_ptr`; `enum`→`enum class`; `strcpy`→`std::string`; `gettimeofday`→`chrono`; `bind`→lambda; CMake `CMAKE_CXX_STANDARD 20`.
- **Go 1.16 → 1.21/1.22**: `ioutil.*`→`os`/`io`; `rand.Seed`→`math/rand/v2` or `rand.NewSource`; `interface{}`→`any`; adopt generics; `errors.As/Is/Join`; `slices`/`maps` stdlib; `log/slog`; bump `go` directive in go.mod.
- **Node.js / TypeScript**: callbacks→`async`/`await`; `var`→`const`/`let`; CJS→ESM `import`; Node 14→20; TS `strict`; `any`→concrete types; `?.`/`??`; drop `request`/`mkdirp` for stdlib `fetch`/`fs.promises`.
- **.NET Framework → .NET 8**: `Web.config`→`appsettings.json`+`IConfiguration`; `ApiController`→`ControllerBase`; EF6→EF Core; `ConfigurationManager`→options pattern; nullable refs; `record`/top-level statements; end-to-end `async`/`await`.
- **PHP 5 → 8**: `mysql_*`→`mysqli`/PDO; `ereg`→`preg`; `create_function`→closures; typed properties; `match`; named args; `readonly`; `?->`; `str_contains`.
- **Ruby 2 → 3**: keyword-arg separation; frozen-string-literals; pattern matching; `filter_map`; rightward assignment; Sorbet/RBS.

### Red (manual — preserve + `tmb-uncertain`)
- behavior-changing deprecations
- C++ ABI breaks affecting public headers — keep ABI or plan rebuild of dependents
- Py2/Py3 semantic differences
- Go `math/rand` seeding semantics changes (pre-1.20 global seed vs auto-seeded)
- .NET Framework Windows-only APIs (`System.Drawing`/registry/WCF), WebForms/EDMX — cross-platform replacement or separate rewrite
- PHP 7/8 breaking changes (`each`/`create_function`/removed exts)
- Ruby 3 keyword-arg breakage — explicit `**` hash
- Scala 3 macro/implicit-search breaks''',
   build_test="Build with the new standard (`mvn -q compile` with java.version 21; `python -m compileall -q`; `cmake --build` with `CMAKE_CXX_STANDARD 20`; `go build ./...` with go.mod `go 1.21`; `npm run build`/`tsc --noEmit` with Node 20; `dotnet build` with `net8.0`; `php -l` / `composer test`; `ruby -c` / `bundle exec rake`); unit tests; **behavior parity**.",
   red_table="| behavior-changing deprecation | manual rewrite |\n| C++ ABI / public-header break | keep ABI or plan rebuild of dependents |\n| Py2/Py3 semantic difference | manual verification |\n| Go math/rand seeding semantics | manual verification (pre-1.20 global seed vs auto-seeded) |\n| .NET Framework Windows-only APIs / WebForms / EDMX | cross-platform replacement or separate rewrite |\n| PHP 7/8 breaking change (each/create_function/removed ext) | manual rewrite |\n| Ruby 3 keyword-argument breakage | manual fix (explicit `**` hash) |\n| Scala 3 macro / implicit-search break | manual port |",
   uncertain="`// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby)",
   plan_recipe="lang-modernize", plan_target="Java 21",
   plan_strategy="Upgrade language version per file; update build config; preserve behavior.",
   plan_build='[{"file":"pom.xml","change":"java.version 8 → 21; spring-boot-starter-parent → 3.2 (javax → jakarta)","rationale":"Java version + Jakarta EE","risk":"med"},{"file":"CMakeLists.txt","change":"set(CMAKE_CXX_STANDARD 20)","rationale":"C++20","risk":"low"},{"file":"go.mod","change":"go 1.16 → 1.21","rationale":"Go version bump","risk":"low"},{"file":"package.json","change":"engines.node 14 → 20; typescript target/lib → ES2022; enable strict mode","rationale":"Node/TS version bump","risk":"med"}]',
   plan_items='[{"path":"src/main/java/com/x/Foo.java","language":"java","obj_type":"file","scope":"application","level":"green","change":"javax.persistence → jakarta.persistence; new Integer() → Integer.valueOf(); BigDecimal.ROUND_DOWN → RoundingMode.DOWN; multi-line string → text block","rationale":"Java 8 → 21 upgrade","risk":"low","est_lines":10,"depends_on":["pom.xml"],"notes":""}]',
   plan_risks='[{"severity":"med","level":"red","scope":"application","point":"public C++ header changes ABI (shared_ptr in API)","min_human_step":"Plan rebuild of downstream dependents; tmb preserves + tmb-uncertain"}]',
   plan_heal='{"build":"mvn -q compile","test":"mvn test","rounds":2}',
 ),
]

def gen_plan(s):
    scope_json = '["object", "application"]' if s["scope"] == "[object, application]" else '["application"]'
    # validate embedded JSON chunks
    for key in ("plan_build", "plan_items", "plan_risks", "plan_heal"):
        json.loads(s[key])
    return (
        '{\n'
        f'  "recipe": "{s["plan_recipe"]}",\n'
        f'  "target": "{s["plan_target"]}",\n'
        f'  "scope": {scope_json},\n'
        f'  "strategy": "{s["plan_strategy"]}",\n'
        '  "order": ["deps", "source", "tests"],\n'
        f'  "build_changes": {s["plan_build"]},\n'
        f'  "items": {s["plan_items"]},\n'
        f'  "risks": {s["plan_risks"]},\n'
        f'  "heal": {s["plan_heal"]}\n'
        '}\n'
    )

VERIFY_KIND = {
 "oracle-to-tdsql-c":"sql","sqlserver-to-tdsql-pg":"sql","mysql-to-tdsql-pg":"sql",
 "mysql-to-tencentdb-mysql":"sql","sql-modernize-tencent":"sql",
 "aws-sdk-to-tencent":"residual","aliyun-sdk-to-tencent":"residual",
 "gcp-sdk-to-tencent":"residual","azure-sdk-to-tencent":"residual",
 "onprem-to-tencent":"onprem","lang-modernize":"lang",
}

for s in SKILLS:
    d = ROOT / s["id"]
    (d/"references").mkdir(parents=True, exist_ok=True)
    (d/"scripts").mkdir(parents=True, exist_ok=True)
    (d/"assets").mkdir(parents=True, exist_ok=True)

    # SKILL.md
    skill = SKILL_TPL.substitute(
        name=s["name"], id=s["id"], description=s["description"], target=s["target"],
        domain_guide=s["domain_guide"], scope=s["scope"], intensity=s["intensity"],
        languages=s["languages"], purpose=s["purpose"], when_to_use=s["when_to_use"],
        procedure_note=s["procedure_note"], assess=s["assess"], plan=s["plan"],
        transform=s["transform"], heal=s["heal"], report=s["report"],
        verification=s["verification"], details_blurb=s["details_blurb"],
        verify_blurb=s["verify_blurb"], domain_file=s["domain_file"], domain_ref=s["domain_ref"])
    (d/"SKILL.md").write_text(skill)

    # references/details.md
    details = DETAILS_TPL.substitute(
        id=s["id"], intro=s["purpose"], target_detail=s["target_detail"],
        grading=s["grading"], build_test=s["build_test"], red_table=s["red_table"],
        uncertain=s["uncertain"])
    (d/"references/details.md").write_text(details)

    # scripts/verify.py
    kind = VERIFY_KIND[s["id"]]
    if kind == "sql":
        v = string.Template(SQL_VERIFY).substitute(
            id=s["id"], dialect=s["dialect"], pg_parse=s["pg_parse"],
            pgnote=s.get("pgnote",""), pgnote2=s.get("pgnote2",""))
    elif kind == "residual":
        v = string.Template(RESIDUAL_VERIFY).substitute(id=s["id"])
    elif kind == "onprem":
        v = string.Template(ONPREM_VERIFY).substitute(id=s["id"])
    else:
        v = string.Template(LANG_VERIFY).substitute(id=s["id"])
    (d/"scripts/verify.py").write_text(v)
    os.chmod(d/"scripts/verify.py", 0o755)

    # assets/plan.example.json
    (d/"assets/plan.example.json").write_text(gen_plan(s))

print("generated", len(SKILLS), "skills")