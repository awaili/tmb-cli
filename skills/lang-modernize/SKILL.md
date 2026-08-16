---
name: lang-modernize
description: This skill should be used when the user asks to "upgrade Java 8 to 17/21", "migrate Python 2 to 3", "modernize C++ to C++17/20", "replace javax with jakarta", or wants a language-version upgrade with no cloud migration. It upgrades Java 8/11→17/21 (javax→jakarta, deprecated APIs, JUnit4→5), Python 2→3 (print/exceptions/iteritems/unicode, modern idioms), or C++03/11→17/20 (smart pointers, std::array/format, constexpr, enum class). Pair with a cloud recipe when also migrating to Tencent Cloud.
version: 0.1.0
recipe: lang-modernize
target: newer language version (same language)
domain_guide: [domains/java.md, domains/python.md, domains/cpp.md]
scope: [application]
intensity: medium
languages: [java, python, cpp]
---

# lang-modernize

Upgrade application code language version with no cloud migration. When cloud migration is also in scope, use `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `onprem-to-tencent` instead (those carry language upgrades incidentally where needed).

## When to use

- A language-version upgrade **without** cloud migration.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The CLI injects the matching `../../domains/{java,python,cpp}.md` per file language. Each guide has a `Language-version upgrade` section; specifics in `references/details.md`.

1. **Assess** -- scan for language-version markers (Java 8 source, Py2 print, C++03/11 idioms); grade blue/green/red.
2. **Plan** -- emit plan.json; build_changes for CMake `CMAKE_CXX_STANDARD 20` / pom `java.version`; items per file.
3. **Transform** -- apply the version-upgrade mappings per file by level; preserve behavior.
4. **Heal** -- feed build errors back; never revert to the old language construct to clear an error.
5. **Report** -- blue/green/red counts + build result.

## Verification

Run `scripts/verify.py <output-dir>` -- runs the per-language build (mvn/compileall/cmake) and reports pass/fail. No source-SDK scan (not a cloud recipe). Behavior parity in `references/details.md`.

## Resources

- `references/details.md` -- per-language upgrade mappings, build & test, red-flag items.
- `scripts/verify.py` -- per-language build runner.
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/{java,python,cpp}.md` -- Language-version upgrade sections (java/python/cpp).
- `../../prompts/` -- the shared phase engine (`00`-`06`).
