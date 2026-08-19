# Domain guide — Decompose a monolith into microservices (cross-cutting)

> Base guide, always injected (frontmatter `base_guide`) for `monolith-to-microservices`. Per-file language guides are injected alongside when transforming an existing source file; this guide covers the cross-cutting decomposition logic that is not keyed on a single language.

## Target

Split one monolithic application into several **independently deployable services**, each owning its **business capability (bounded context)**, its **own data store/schema**, and its **own build + entrypoint + config**. Services communicate **over the network** (HTTP/gRPC synchronous, CKafka/CMQ asynchronous), never via in-process imports across a service boundary. Pair with `containerize-tencent` so each extracted service ships as a container on TKE. Behavior preserved; the decomposition is structural.

## How to identify a service boundary (bounded context)

Boundaries are decided from the codebase structure, not guessed. Weight, in order:

1. **Package / module structure** — the monolith's own package tree is the strongest hint. A top-level package under the app's root group (e.g. `com.x.orders`, `com.x.billing`, `com.x.inventory`, `com.x.shipping`, `com.x.user`) is a candidate service. Keep the existing module boundaries the team already drew; do not invent finer cuts than the code supports.
2. **Data ownership** — a cohesive set of tables/repos owned by one module = one service. Each table is owned by **exactly one** service; other services read it via the owner's API, not a direct DB query.
3. **Controller → service → repository seams** — the existing layered seams are the extraction points: cut at the service-layer interface, expose it over HTTP/gRPC, keep the repo behind the new service.
4. **Lifecycle / scale** — only split out a service when it has a different change cadence or scale need. If two modules change together every release and scale identically, keep them together (a "modular monolith" is a valid target — not everything must be a separate process).

**Conservative default:** when in doubt, extract **2–4 services**, not 20. Over-splitting creates chatty networks and distributed transactions. Start with the clearest bounded contexts (orders, billing, inventory, user) and leave the rest in a "core" service.

## Extraction patterns (in-process → network)

| monolith pattern | microservice replacement | notes |
|---|---|---|
| `orderService.charge(...)` in-process call | HTTP/gRPC client to billing-svc | define a contract (OpenAPI/proto); add timeout + retry + idempotency key |
| `repo.queryOrders(...)` shared repository | the owning service's API | other services call the API; the owner keeps the repo |
| one shared `DataSource` / connection pool for all modules | one DB/schema per service | never share a mutable DB across services (red flag) |
| shared in-memory cache / `static` registry | externalized to TencentDB for Redis | state must leave the process |
| process-local lock (`synchronized`, file lock) | distributed lock (Redis) across service replicas | each replica has its own lock → duplicate writes; same statelessness rule as the monolith, now across replicas of one service |
| HTTP session / uploaded files / local `/tmp` state | Redis session store / COS object storage / stdout logs | the extracted service inherits the container statelessness rules (see `domains/container.md` "Stateless & lifecycle") — not just the inter-service split |
| in-process scheduler (`@Scheduled`, Celery beat, Quartz, Sidekiq cron, Hangfire) in the new service | ShedLock / leader election, or move the job to a TKE `CronJob`, or `replicas: 1` | a scheduler in a multi-replica service fires on every replica → duplicate jobs; do not leave unchanged under `replicas: N` |
| `new OrderEvent(...)` handled in-process (sync) | publish to **CKafka** / **CMQ**, consumer in another service | async = loose coupling; prefer async for cross-context flows |
| `TransactionManager` spanning modules (2-phase / `@Transactional` across repos) | **saga / outbox** — local tx + an outbox table + a publisher, or orchestrator | distributed 2PC is a red flag; redesign to eventual consistency |
| shared config class | each service's own `application.yml`/`.env` (12-factor) | no shared mutable config object |
| shared utility/helper classes | a **shared-lib** module (own build file, depended on by services) | duplication of a trivial helper is acceptable; share only via a clean library |

## Contracts (the API each service exposes)

Every extracted service that is called by others needs a stable contract:

- **HTTP/REST** → OpenAPI YAML (`contract: openapi`): paths, request/response schemas, auth, error codes. Server implements it; clients are generated or hand-written against it.
- **gRPC** → `.proto` (`contract: proto`): service + messages; generate stubs per language.
- Put contracts in a `contracts/` or per-service `api/` dir; the `creates[]` `kind: contract` emits the file.

A service's **public package names are stable** (do not rename them during extraction — the transform rule "public contract stable" applies).

## Data ownership (the hardest part)

- Each table is owned by **one** service. If the monolith has one shared DB, the plan assigns each table to an owner; other services stop reading it directly and call the owner.
- Migrations: the owner service owns the schema migrations for its tables.
- If two services genuinely need the same data with low latency, consider **CQRS / a read model** (owner publishes events, a consumer materializes a read copy) rather than sharing the DB.
- **Never** leave a table read/written by two services — that is a red flag (preserve + `tmb-uncertain` and flag for manual redesign).

## Inter-service communication rules

- **Sync (HTTP/gRPC):** timeout (e.g. 2–5s), retry with backoff, **idempotency key** for writes, circuit breaker for dependent services. Never block indefinitely. (These same rules apply to a service's calls to its **own** external deps — DB, third-party APIs — not only to calls to sibling services; see `domains/container.md` "Outbound resilience".)
- **Async (CKafka/CMQ):** at-least-once delivery → consumers must be idempotent; use a dedup key / outbox. Prefer async for cross-context workflows (order placed → billing → shipping).
- Never make a synchronous call across a *context boundary* on the request path of another sync call if it can be async — avoid synchronous request chains longer than 2 services.

## Per-service statelessness & observability

Each extracted service becomes an independently scalable container (pair with `containerize-tencent`) and inherits the full cloud-native rules in `domains/container.md` — the decomposition alone is not enough:

- **Stateless:** each service's HTTP session, in-memory cache, process-local locks, local file uploads, and in-process schedulers must leave the process (Redis / COS / distributed lock / ShedLock-or-TKE-CronJob), exactly as for a containerized monolith. A scheduler left in a multi-replica service fires on every replica → duplicate jobs.
- **Observability:** each service emits the three signals — structured JSON logs to stdout, a `/metrics` Prometheus endpoint, and OpenTelemetry traces with `trace_id` propagated across inter-service calls (inject on the outbound HTTP/gRPC/MQ, extract on inbound). The trace context crossing the new service boundary is what makes a split-system debuggable.
- **Resilience:** each service wraps its outbound calls (to sibling services AND to its own DB / third-party APIs) with timeout + retry(backoff+jitter, idempotency key) + circuit breaker + graceful degradation.

## Per-language client/server framework mapping

| language | HTTP server | HTTP client | gRPC | async (CKafka/CMQ) |
|---|---|---|---|---|
| **Java** (JVM; Kotlin/Scala) | Spring Boot (`@RestController`) | `RestClient`/`WebClient` | grpc-java | kafka-clients → CKafka; tencentcloud-sdk-java cmq |
| **Python** | FastAPI / Flask | `httpx` (async) / `requests` | grpcio | kafka-python → CKafka; tencentcloud-sdk-python cmq |
| **Go** | `net/http` / go-kit | `net/http` | grpc-go | segmentio/kafka-go → CKafka |
| **Node.js/TS** | Express / Fastify | undici/fetch | @grpc/grpc-js | kafkajs → CKafka; tencentcloud-sdk-nodejs cmq |
| **C# / .NET** | ASP.NET Core Minimal API | `HttpClient` | grpc-dotnet | Confluent.Kafka → CKafka |
| **C++** | httplib / Pistache | cpr / libcurl | grpc-cpp | librdkafka → CKafka |
| **PHP** | FrankenPHP / Laravel | Guzzle | grpc-php | rdkafka → CKafka |
| **Ruby** | Sinatra / Rails API | `HTTParty`/Faraday | grpc-ruby | rdkafka-ruby → CKafka |

## What `creates[]` / `items[]` / `services[]` look like for this skill

- **`services[]`** (top-level, decomposition map): one entry per service — `name`, `source_roots` (the monolith packages being extracted into it), `db_owner` (tables it owns), `contracts` (contract file(s) it exposes), `depends_on` (other services it calls).
- **`creates[]`** (net-new files):
  - per service: its own build file (`kind: service-module`, e.g. `services/billing/pom.xml`) + entrypoint source (`@SpringBootApplication` / `FastAPI()` / `main()`).
  - per contract: `kind: contract` (OpenAPI YAML / `.proto`).
  - a shared library if shared code is extracted: `kind: shared-lib`.
  - optionally per service `Dockerfile` + `k8s/*.yaml` — but **prefer pairing with `containerize-tencent`** for the container/manifest artifacts; this skill focuses on the code split + contracts + build files. If run alone, emit Dockerfiles/manifests as `creates[]` too (using `domains/container.md`).
- **`items[]`** (existing source files rewritten):
  - in-process cross-boundary call sites → replaced with an HTTP/gRPC client call to the other service (or a CKafka publish for async). Each such file is a `green` item; its `change` says exactly which call becomes which client method/endpoint.
  - config files externalized (12-factor) → `build_changes`.
- **`risks[]`** (red, manual): shared mutable DB across services; a distributed transaction spanning contexts; a chatty call graph that should stay in one service; a boundary that can't be cleanly separated by language (e.g. C++ translation units sharing static state). Preserve + `tmb-uncertain`; flag for manual redesign.

## Grading (blue/green/red)

### Blue (keep verbatim / move as-is)
- A module's internal implementation files that move wholesale into a service with no cross-boundary change — copied verbatim into the service dir, only the package/import root changes if the service gets its own group.

### Green (auto-convert)
- In-process cross-boundary call → HTTP/gRPC client call (with timeout/retry/idempotency).
- Shared repo call → call the owning service's API.
- Async cross-context flow → publish to CKafka/CMQ.
- New per-service build file + entrypoint (creates).
- New contract file (creates).
- Config externalization (build_changes).

### Red (manual — preserve + `tmb-uncertain`)
- A shared mutable DB read/written by two would-be services — redesign ownership; do not split naively.
- A distributed transaction (`@Transactional` spanning two contexts, 2PC) — redesign to saga/outbox; the transactional boundary cannot be auto-split.
- A call graph so chatty that splitting creates hundreds of network calls — collapse those modules back into one service; reconsider the boundary.
- C++/static-state coupling across a prospective boundary — shared statics/globals across translation units; manual redesign.
- A service with no clean data owner (every table touched by 3+ modules) — bounded context is unclear; keep monolith, flag.

## Red-flag items (manual)

| shared mutable DB across services | assign one owner per table; other services call the owner; or keep monolith; `tmb-uncertain` |
| distributed transaction spanning contexts | saga/outbox redesign; `tmb-uncertain` |
| chatty call graph (100s of cross-calls) | collapse into one service; reconsider boundary; `tmb-uncertain` |
| C++ static/global state across a boundary | manual redesign; `tmb-uncertain` |
| no clean data owner (every table touched by 3+ modules) | keep monolith; `tmb-uncertain` |

Preserve each red item and add `tmb-uncertain` (the host-language comment syntax); never force a split that breaks transactional/state invariants. The verify gate fails only on a residual **in-process import across a declared service boundary** — every other red item is preserved + flagged.