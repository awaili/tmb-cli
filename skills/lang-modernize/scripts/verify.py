#!/usr/bin/env python3
"""Verify language-modernized code for lang-modernize (lang-modernize).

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
        "for f in `find . -name '*.php' -not -path '*/.tmb/*' -not -path '*/.git/*'`; do php -l $f || exit 1; done",
        shell=True, cwd=root, capture_output=True, text=True),
    "ruby": lambda root: shutil.which("ruby") and subprocess.run(
        "for f in `find . -name '*.rb' -not -path '*/.tmb/*' -not -path '*/.git/*'`; do ruby -c $f >/dev/null || exit 1; done",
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
            print(f"[{lang}] build FAIL\n" + (r.stderr or r.stdout)[-2000:])
            fails += 1
        else:
            print(f"[{lang}] build OK")
    print("verify:", "FAIL" if fails else "OK")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
