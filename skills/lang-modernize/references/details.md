# lang-modernize -- target specifics

Upgrade application code language version with no cloud migration. When cloud migration is also in scope, use `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `onprem-to-tencent` instead (those carry language upgrades incidentally where needed).

## Target

Newer language version, same language: Java 8/11 → 17/21; Python 2 → 3; C++ 03/11 → 17/20.

## Grading

Blue = already-modern code; Green = Java (javax→jakarta, `new Integer()`→`Integer.valueOf()`, `BigDecimal.ROUND_*`→`RoundingMode`, `sun.misc.BASE64Encoder`→`java.util.Base64`, JUnit4→5, text blocks/var/switch/record), Python (print stmt→fn, `except E,e`→`except E as e`, iteritems/has_key→items/in, unicode/basestring→str, urllib2→urllib.request, xrange→range, drop six/__future__; f-strings/pathlib/dataclasses/type hints/asyncio.run), C++ (new/delete→make_unique/make_shared, C arrays→std::array/vector, printf→std::format, macro constants→constexpr, typedef→using, NULL→nullptr, auto_ptr→unique_ptr, enum→enum class, strcpy→std::string, gettimeofday→chrono, bind→lambda; CMake CMAKE_CXX_STANDARD 20); Red = behavior-changing deprecations, ABI breaks affecting public headers (C++), Py2/Py3 semantic differences.

## Build & test

Build with the new standard (`mvn -q compile` with java.version 21; `python -m compileall -q`; `cmake --build` with `CMAKE_CXX_STANDARD 20`); unit tests; **behavior parity**.

## Red-flag items (manual)

| behavior-changing deprecation | manual rewrite |
| C++ ABI / public-header break | keep ABI or plan rebuild of dependents |
| Py2/Py3 semantic difference | manual verification |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++), `# tmb-uncertain: <reason>` (Python) above it; never force-convert.
