---
name: monolith-to-microservices
description: This skill should be used when the user asks to "split a monolith into microservices", "decompose a monolith", "extract services", "break up the monolith", "introduce service boundaries / bounded contexts", or mentions moving from a single deployable to multiple services with inter-service HTTP/gRPC/CKafka communication and per-service data. Heavy, structural refactor — extracts services into self-contained modules, replaces in-process cross-boundary calls with network calls, defines API contracts, and assigns data ownership. Pair with containerize-tencent to ship each service as a container on TKE.
version: 0.1.0
recipe: monolith-to-microservices
target: services on Tencent TKE (per-service build, contract, data)
base_guide: domains/microservice.md
domain_guide: [domains/java.md, domains/python.md, domains/cpp.md, domains/go.md, domains/javascript.md, domains/csharp.md, domains/php.md, domains/ruby.md]
scope: [application]
intensity: heavy
languages: [java, python, cpp, go, javascript, csharp, php, ruby]
---

# monolith-to-microservices

Decompose one monolithic application into several independently deployable services, each owning a bounded context, its own data, build, and entrypoint. In-process cross-boundary calls become network calls (HTTP/gRPC sync, CKafka/CMQ async); shared mutable DBs are assigned a single owner; contracts are defined. **Structural** — emits new per-service build files + entrypoints + contracts (`creates[]`), and rewrites cross-boundary call sites (`items[]`).

## When to use

- A monolith (Java/Python/C++/Go/JS/C#/PHP/Ruby) being split into 2–N services along bounded-context lines.
- Introducing service boundaries + inter-service communication where there were in-process calls.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The CLI injects `../../domains/microservice.md` (base, always) plus the matching `../../domains/<lang>.md` per file language. Decomposition is conservative: default to **2–4 services**, keep the modules the team already drew, keep modules that change together in one service.

1. **Assess** — identify candidate bounded contexts from package/module structure + table/repo ownership + controller→service→repo seams; flag shared mutable DB, distributed transactions, chatty call graphs, static/global state across a prospective boundary (red). Grade blue/green/red.
2. **Plan** — emit `plan.json` with `services[]` (the decomposition map: name, source_roots, db_owner, contracts, depends_on). `creates[]`: per-service build file (`kind: service-module`) + entrypoint source; per contract (`kind: contract` — OpenAPI/proto); a shared lib if shared code is extracted (`kind: shared-lib`); optionally per-service `Dockerfile` + `k8s/*.yaml` (or pair with `containerize-tencent`). `items[]`: each in-process cross-boundary call site → HTTP/gRPC client (timeout/retry/idempotency) or CKafka publish. **Each extracted service inherits the container rules** — flag per-service statelessness (session/cache/lock/uploads/in-process scheduler → Redis/COS/distributed-lock/ShedLock-or-TKE-CronJob) and observability (stdout logs + `/metrics` + OpenTelemetry trace_id propagated across the new service boundary) as `items[]`/`build_changes`; a scheduler left under a multi-replica service fires on every replica. `risks[]`: shared mutable DB across services, distributed transaction spanning contexts, chatty graph, C++ static-state coupling, no clean data owner — preserve + `tmb-uncertain`.
3. **Transform** — generate the new service modules/contracts (via `04b-create.md`); rewrite cross-boundary call sites to network calls; move a module's files into its service dir verbatim (only the package root changes if the service gets its own group); put shared code in a `common`/`shared` library (not a service, so imports into it are allowed). Never leave a direct import from one service into another's package.
4. **Heal** — feed per-service build errors back; never revert a network call back to an in-process call to clear an error.
5. **Report** — blue/green/red counts + the structural verify gate (services self-contained, no cross-service in-process imports).

## Verification

Run `scripts/verify.py <output-dir>` — stdlib-only gate: detects each service as a subdirectory with its own build manifest (excluding `common`/`shared`/`lib`/`proto`/`contracts`); asserts >=2 services; **hard gate**: no in-process import across a declared service boundary, for every supported language — Java (`import <other-svc-pkg>.`), Go (`import "<other-svc-module>/"`), C# (`using <other-svc-ns>.`), Python (`import <other-svc-module>`), PHP (`use <other-svc-ns>\…`), JS/TS (`require("<other-svc-pkg>")` / `import … from`), Ruby (`require "<other-svc>"` / `require_relative "../<other-svc>/"`), C++ (`#include "../<other-svc>/"`); relative `../<sibling>/` imports across services are flagged too. Imports into a `common`/`shared`/`lib` sibling are allowed (the shared library). Contract/healthcheck gaps are warnings only. Exit non-zero only on a cross-service in-process import (or <2 services, which means no decomposition happened).

## Resources

- `references/details.md` — boundary identification, extraction patterns, contracts, data ownership, per-language client/server framework mapping, grading, red-flag items.
- `scripts/verify.py` — stdlib structural gate (self-contained services, no cross-service in-process imports).
- `assets/plan.example.json` — a concrete example `plan.json` for this recipe.
- `../../domains/microservice.md` — base guide (always injected): decomposition logic, contracts, data ownership, red flags.
- `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` — per-language build/SDK references (injected when transforming an existing source file).
- `../../prompts/` — the shared phase engine (`00`-`06`, `04b-create`).