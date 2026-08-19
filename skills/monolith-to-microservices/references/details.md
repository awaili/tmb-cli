# monolith-to-microservices -- target specifics

Decompose a monolith into several independently deployable services along bounded-context lines. Structural: emits new per-service build/entrypoint/contract files; rewrites in-process cross-boundary calls to network calls; assigns data ownership.

## Target

A set of services (default **2–4**), each: own bounded context, own build file, own entrypoint, own config, own DB/schema (one owner per table). Services talk over HTTP/gRPC (sync) or CKafka/CMQ (async), never in-process imports across a boundary. Pair with `containerize-tencent` to ship each as a container on TKE.

## Identifying a service boundary (in priority order)

1. **Package / module structure** — the monolith's own top-level packages (`com.x.orders`, `com.x.billing`, `com.x.inventory`, `com.x.user`) are the candidate services. Keep the boundaries the team already drew; don't invent finer cuts than the code supports.
2. **Data ownership** — a cohesive set of tables/repos owned by one module = one service. Each table owned by exactly one service.
3. **Controller→service→repository seams** — cut at the service-layer interface; expose it over HTTP/gRPC; keep the repo behind the new service.
4. **Lifecycle / scale** — split only when a module has a different change cadence or scale need. A "modular monolith" is a valid target — not everything must be a separate process.

Default to 2–4 services. Over-splitting → chatty networks + distributed transactions.

## Extraction patterns

| monolith pattern | microservice replacement |
|---|---|
| `orderService.charge(...)` in-process | HTTP/gRPC client to billing-svc (timeout + retry + idempotency key) |
| shared repo call | call the owning service's API |
| one shared `DataSource` | one DB/schema per service |
| shared in-memory cache / `static` registry | TencentDB for Redis (state leaves the process) |
| process-local lock (`synchronized`, file lock) | distributed lock (Redis) across the new service's replicas |
| HTTP session / uploaded files / local `/tmp` / in-process scheduler | Redis session / COS / stdout logs / ShedLock-or-TKE-CronJob | each extracted service inherits container statelessness (see `domains/container.md`) — a scheduler left under `replicas: N` fires on every replica |
| sync `new OrderEvent(...)` handled in-process | publish to CKafka/CMQ, consumer in another service |
| `@Transactional` spanning modules | saga / outbox (local tx + outbox table + publisher) — never distributed 2PC |
| shared utility classes | a `common`/`shared` library module (own build, depended on by services) |

## Contracts

- HTTP/REST → OpenAPI YAML (`creates[] kind: contract`): paths, schemas, auth, errors.
- gRPC → `.proto` (`creates[] kind: contract`).
- Public package names stable (do not rename during extraction).

## Data ownership

- Each table owned by one service; others call the owner's API (no direct cross-service DB read/write).
- Owner owns its schema migrations.
- Same data needed low-latency by another service → CQRS/read model (events → materialized read copy), not a shared DB.
- Never two services read/write the same table (red flag → preserve + `tmb-uncertain`).

## Per-language client/server framework mapping

| language | HTTP server | HTTP client | gRPC | async (CKafka/CMQ) |
|---|---|---|---|---|
| Java (JVM; Kotlin/Scala) | Spring Boot `@RestController` | `RestClient`/`WebClient` | grpc-java | kafka-clients → CKafka; tencentcloud-sdk-java cmq |
| Python | FastAPI/Flask | `httpx` (async) / `requests` | grpcio | kafka-python → CKafka; tencentcloud-sdk-python cmq |
| Go | `net/http`/go-kit | `net/http` | grpc-go | segmentio/kafka-go → CKafka |
| Node.js/TS | Express/Fastify | undici/fetch | @grpc/grpc-js | kafkajs → CKafka |
| C#/.NET | ASP.NET Core Minimal API | `HttpClient` | grpc-dotnet | Confluent.Kafka → CKafka |
| C++ | httplib/Pistache | cpr/libcurl | grpc-cpp | librdkafka → CKafka |
| PHP | FrankenPHP/Laravel | Guzzle | grpc-php | rdkafka → CKafka |
| Ruby | Sinatra/Rails API | HTTParty/Faraday | grpc-ruby | rdkafka-ruby → CKafka |

## Plan shape

- `services[]`: `{name, source_roots, db_owner, contracts, depends_on}`.
- `creates[]`: per service — build file (`kind: service-module`) + entrypoint; per contract (`kind: contract`); shared lib (`kind: shared-lib`); optionally `Dockerfile` + `k8s/*.yaml` (or pair with `containerize-tencent`).
- `items[]`: each cross-boundary call site → network call (green); the `change` says exactly which call becomes which client method/endpoint.
- `risks[]`: shared mutable DB; distributed transaction spanning contexts; chatty graph; C++ static-state coupling; no clean data owner — preserve + `tmb-uncertain`.

## Grading

### Blue (keep verbatim / move as-is)
- A module's internal files moved wholesale into a service with no cross-boundary change — only the package/import root may change.

### Green (auto-convert)
- In-process cross-boundary call → HTTP/gRPC client (timeout/retry/idempotency).
- Shared repo call → owning service's API.
- Async cross-context flow → CKafka/CMQ publish.
- New per-service build file + entrypoint (creates).
- New contract (creates).
- Config externalization (build_changes).
- Per-service statelessness + observability: HTTP session/cache/locks/uploads/scheduler leave the process (Redis/COS/distributed lock/ShedLock-or-TKE-CronJob); each service emits structured stdout logs + `/metrics` + OpenTelemetry traces (trace_id propagated across the new service boundary). See `domains/container.md`.

### Red (manual — preserve + `tmb-uncertain`)
- Shared mutable DB read/written by two would-be services — assign one owner or keep monolith.
- Distributed transaction (`@Transactional` spanning contexts, 2PC) — saga/outbox redesign.
- Chatty call graph (100s of cross-calls) — collapse into one service; reconsider boundary.
- C++ static/global state across a prospective boundary — manual redesign.
- No clean data owner (every table touched by 3+ modules) — keep monolith.

## Build & test

- Per-service build (`mvn -q compile` / `python -m compileall` / `go build ./...` / `dotnet build` / `cmake --build` / `npm run build` / `php -l` / `ruby -c`).
- Contract compile (`openapi-cli lint` / `protoc` if available).
- Integration: each service builds standalone; no cross-service import remains (verify gate).

## Red-flag items (manual)

| shared mutable DB across services | assign one owner per table; or keep monolith; `tmb-uncertain` |
| distributed transaction spanning contexts | saga/outbox redesign; `tmb-uncertain` |
| chatty call graph (100s of cross-calls) | collapse into one service; reconsider boundary; `tmb-uncertain` |
| C++ static/global state across a boundary | manual redesign; `tmb-uncertain` |
| no clean data owner (3+ modules per table) | keep monolith; `tmb-uncertain` |

Preserve each red item and add `tmb-uncertain`; never force a split that breaks transactional/state invariants. The verify gate fails only on a residual in-process import across a declared service boundary (or on <2 services — no decomposition).