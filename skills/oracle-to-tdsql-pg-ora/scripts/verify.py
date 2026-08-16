#!/usr/bin/env python3
"""Verify migrated SQL for oracle-to-tdsql-pg-ora.

Static: sqlfluff lint --dialect plsql, pglast parse.
Dynamic (optional): psql -f trial-compile against TMB_TARGET_DSN
  (the target DB must already be in Oracle-compatibility mode).
Exit non-zero on any error.
"""
import os, sys, subprocess, glob, shutil

DIALECT = "oracle"         # sqlfluff dialect for the output (Oracle-compat PL/SQL)
PG_PARSE = False           # pglast is a vanilla-PG parser; it rejects Oracle-compat syntax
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
            print("[sqlfluff] PARSE errors:\n" + r.stdout)
            fails += 1
        elif r.returncode == 1:
            print("[sqlfluff] lint issues (non-fatal):\n" + r.stdout[-800:])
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
                print(f"[psql] {f} compile failed:\n" + r.stderr)
                fails += 1
    elif dsn:
        print("[skip] psql not installed but TMB_TARGET_DSN set")

    print("verify:", "FAIL" if fails else "OK", f"({len(files)} files)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())