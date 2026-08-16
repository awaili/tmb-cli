#!/usr/bin/env python3
"""Hard gate: scan migrated code for residual source-SDK references (aliyun-sdk-to-tencent).

Target: zero hits (excluding .tmb/backup and .git). Any residual = incomplete migration.
"""
import os, sys, re

PATTERNS = [
    r"\bboto3\b", r"\bbotocore\b", r"\boss2\b", r"aliyun[-_]python[-_]sdk",
    r"com\.alibaba", r"com\.aliyun", r"software\.amazon\.awssdk", r"com\.amazonaws",
    r"\baws-cpp-sdk\b", r"oracle\.jdbc", r"\bojdbc\b", r"\bcx_Oracle\b", r"\boracledb\b",
    r"com\.google\.cloud", r"google\.cloud", r"google-cloud-",
    r"com\.azure", r"com\.microsoft\.azure", r"\bazure\.storage\b", r"\bazure\.identity\b", r"azure-mgmt-", r"Microsoft\.Azure",
]
EXTS = (".py", ".java", ".kt", ".js", ".ts", ".cpp", ".cc", ".h", ".hpp", ".cxx",
        ".xml", ".yml", ".yaml", ".properties", ".gradle", ".txt", ".cmake")
NAMED = ("pom.xml", "CMakeLists.txt")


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
        print(f"\n{len(hits)} hit(s) -- migration incomplete.")
        return 1
    print("residual source-SDK scan: OK (0 hits)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
