#!/usr/bin/env python3
"""Verify migrated code/config for onprem-to-tencent (onprem-to-tencent).

Checks that connection configs no longer point at self-hosted hosts
(localhost / 127.0.0.1 / 192.168.* / 10.* / 172.16-31.* placeholders left in
config), and that Tencent Cloud regions/credentials are present. Warnings only
-- review manually. Exit non-zero if self-hosted endpoints remain in config.
"""
import os, sys, re

CFG_EXT = (".yml", ".yaml", ".properties", ".env", ".conf", ".ini", ".toml", ".py", ".xml", ".json",
           ".java", ".cpp", ".cc", ".cxx", ".c", ".h", ".hpp")
SELF_HOST = re.compile(r"(\b127\.0\.0\.1\b|\blocalhost\b|\b192\.168\.\d|\b10\.\d|\b172\.(1[6-9]|2[0-9]|3[01])\.)")
TENCENT = re.compile(r"ap-[a-z]+\d?|TENCENTCLOUD_SECRET_ID|cos\.ap-|tencentcloudapi\.com")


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
        print("self-hosted endpoints still in code/config (review):")
        for p, m in leftover:
            print(f"  {p}: {m}")
        return 1
    print("self-hosted endpoint scan: OK (none in code/config)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
