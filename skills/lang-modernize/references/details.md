# lang-modernize -- target specifics

Upgrade application code language version with no cloud migration. When cloud migration is also in scope, use `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `onprem-to-tencent` instead (those carry language upgrades incidentally where needed).

## Target

Newer language version, same language: Java 8/11 → 17/21; Python 2 → 3; C++ 03/11 → 17/20; Go 1.16 → 1.21/1.22; Node.js 14/16 → 20 / TypeScript strict; .NET Framework 4.x → .NET 8; PHP 5 → 8; Ruby 2 → 3; Kotlin 1.x → 2.x; Scala 2.12 → 2.13/3.

## Grading

### Blue (already modern)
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
- Scala 3 macro/implicit-search breaks

## Build & test

Build with the new standard (`mvn -q compile` with java.version 21; `python -m compileall -q`; `cmake --build` with `CMAKE_CXX_STANDARD 20`; `go build ./...` with go.mod `go 1.21`; `npm run build`/`tsc --noEmit` with Node 20; `dotnet build` with `net8.0`; `php -l` / `composer test`; `ruby -c` / `bundle exec rake`); unit tests; **behavior parity**.

## Red-flag items (manual)

| behavior-changing deprecation | manual rewrite |
| C++ ABI / public-header break | keep ABI or plan rebuild of dependents |
| Py2/Py3 semantic difference | manual verification |
| Go math/rand seeding semantics | manual verification (pre-1.20 global seed vs auto-seeded) |
| .NET Framework Windows-only APIs / WebForms / EDMX | cross-platform replacement or separate rewrite |
| PHP 7/8 breaking change (each/create_function/removed ext) | manual rewrite |
| Ruby 3 keyword-argument breakage | manual fix (explicit `**` hash) |
| Scala 3 macro / implicit-search break | manual port |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby) above it; never force-convert.
