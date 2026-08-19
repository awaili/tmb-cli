# Domain guide — Containerize onto Tencent TKE (cross-cutting)

> Base guide, always injected (frontmatter `base_guide`) for `containerize-tencent`. Per-file language guides (`domains/java.md`, `domains/python.md`, ...) are injected alongside when transforming an existing source file; this guide covers the additive container/orchestration artifacts that have no source-language analogue.

## Target

Wrap the application (or each already-split service) into a **reproducible container image** and a **Tencent Kubernetes Engine (TKE)** deployment: `Dockerfile` → build → push to **Tencent Container Registry (TCR)** → `Deployment`+`Service` (+ ConfigMap/Secret/Ingress/HPA as needed) on a TKE cluster. Behavior preserved; this is an additive packaging + orchestration step, not a code rewrite — except 12-factor config externalization (ports/DB url/credentials → env).

## Hard rules (the verify gate enforces these)

1. **Images → TCR.** Every `image:` in a manifest / compose MUST reference Tencent TCR: `ccr.ccs.tencentyun.com/<namespace>/<repo>:<tag>` (or a region-specific TCR instance `tcr-<region>.tencentyun.com/<ns>/<repo>:<tag>`). A `latest` tag is allowed only for dev; prefer a version/commit tag. No `nginx:latest`-style public images for the app service (base images for builder/runtime stages are exempt — those are `FROM` lines, not deployed `image:` refs).
2. **No literal secrets, anywhere.** `SecretId` / `SecretKey` / `TENCENTCLOUD_SECRET_KEY=<value>` / DB passwords / API keys must NEVER appear as a literal in a `Dockerfile` (`ENV`/`ARG`/`COPY`), a manifest (`env:` value), or `docker-compose` (`environment:` value). Inject via:
   - K8s: `Secret` object + `env.valueFrom.secretKeyRef`, or a mounted `secret` volume; the pod references the name, never the value.
   - compose: `${VAR}` referencing a gitignored `.env` (never commit the `.env`).
   - runtime: `os.environ[...]` / `System.getenv(...)` in code (the `onprem`/cloud skills already externalize this).
3. **Probes.** Every `Deployment` that serves traffic has `livenessProbe` + `readinessProbe` on the framework's health endpoint (table below). Start with `readinessProbe` (gate traffic until healthy) and add `livenessProbe` (restart on deadlock) per the framework's liveness support. For a slow-starting app (large JVM warmup, heavy init), add a `startupProbe` so liveness does not restart the Pod during startup.
4. **12-factor config.** Externalize everything environment-specific: `server.port → ${PORT:8080}`, DB url `→ ${DB_URL}`, region `→ ${COS_REGION}`, credentials `→ ${SECRET_ID}/${SECRET_KEY}` (from Secret). The container image is identical across dev/staging/prod; only env differs.
5. **Stateless process.** A Pod is disposable and may run as `replicas: N`. No state may live only in the process or on the container's local disk — see "Stateless & lifecycle" below. The verify gate warns on in-process schedulers under multi-replica without a lock.
6. **Foreground process.** The container's PID 1 MUST be the application itself — never `nohup`, a daemon, or a supervisor that backgrounds the app. A process that forks into the background exits the container. Wrap a legacy daemon so the foreground process stays attached (e.g. drop `-d`/`--daemon`, or use a foreground mode).
7. **Graceful shutdown.** On `SIGTERM` (Pod termination) the app must stop accepting new requests, drain in-flight ones, release resource handles (DB pools, MQ consumers, schedulers, file handles), then exit — bounded by `terminationGracePeriodSeconds` (set ≥ the longest expected request/job; default 30s). Add a `preStop` hook where the framework does not stop the listener on SIGTERM immediately. A process that dies hard mid-request loses in-flight work.

## Stateless & lifecycle (beyond config)

12-factor config externalization (rule 4) is necessary but not sufficient. A containerized app with `replicas: N` must also shed **in-process and on-disk state** and cooperate with the container lifecycle, or replicas will diverge and rolling updates will drop traffic. When the source already does one of these correctly, leave it (blue); otherwise treat as a `green` `items[]` rewrite or a `build_changes` config switch.

### What state must leave the process / disk

| in-process / on-disk state | cloud-native replacement | notes |
|---|---|---|
| HTTP session (in-memory `HttpSession` / `session["x"]`) | TencentDB for Redis (session store) | sticky sessions break on rolling update; externalize even for N=1 to be safe |
| uploaded files written to local `uploads/` / `data/` | Tencent COS (object storage) | local disk is ephemeral; a file written on Pod A is gone from Pod B and lost on restart |
| files written to `/tmp`, logs to local log files | stdout/stderr (logs); COS/Redis (any state) | `/tmp` and any writable layer are NOT durable — never store state there |
| in-memory cache (`static` map, `@Cacheable` in-process) | TencentDB for Redis | each replica has its own cache → stale, inconsistent; move to a shared store |
| process-local lock (`synchronized`, `Lock`, file lock) | distributed lock (Redis) | a lock held on Pod A does not block Pod B → duplicate writes |
| in-process scheduler (`@Scheduled`, Quartz, Celery beat, APScheduler, Sidekiq cron, Hangfire, robfig/cron, Laravel scheduler) | **ShedLock / leader election** to run on one replica only; OR move to a TKE `CronJob`; OR pin the scheduler service to `replicas: 1` | a scheduler in a multi-replica Deployment fires on EVERY replica → duplicate jobs. **Do not leave an in-process scheduler unchanged under `replicas: N`.** |
| sticky/affinity assumptions, host-local singletons | none — the app must assume N identical copies | rework any "only one instance" logic (in-memory counters, sequence generators → DB/Redis) |

### Per-language distributed-lock / scheduler-interop hints

| language | distributed lock | scheduler dedup |
|---|---|---|
| Java (JVM) | ShedLock (`@SchedulerLock`) on top of a JDBC/Redis lock provider | ShedLock for `@Scheduled`/Quartz; or Spring `@SchedulerLock`; or TKE CronJob |
| Python | `redis.lock` / `pottery` | APScheduler/Celery beat → Redis lock around the job body; or TKE CronJob |
| Go | `redsync` / `go-redsync` | robfig/cron → leader election or single-leader; or TKE CronJob |
| Node.js/TS | `redlock` | node-cron → redlock; or TKE CronJob |
| C#/.NET | `RedLock.net` / `DistributedLock` | Hangfire/Quartz → distributed lock or `DisallowConcurrentExecution` + lock; or TKE CronJob |
| C++ | `redis++` lock | manual Redis lock around the scheduled body; or TKE CronJob |
| PHP | `php-lock/lock` (Redis) | Laravel scheduler → Redis `cache()->lock()`; or TKE CronJob |
| Ruby | `redis-rb` lock / `sidekiq-unique-jobs` | Sidekiq → `sidekiq-unique-jobs`; or TKE CronJob |

### Graceful shutdown (rule 7) — concrete shape

- **K8s side:** set `terminationGracePeriodSeconds` to ≥ the longest in-flight request/job (e.g. 60–120s for slow jobs); add a `preStop` hook (`exec` sleep or an HTTP call to a "stop accepting traffic" endpoint) so the endpoint-deregistration race does not drop new requests onto a Pod that is already draining.
  ```
  spec:
    terminationGracePeriodSeconds: 60
    containers:
    - name: order-svc
      ...
      lifecycle:
        preStop: { exec: { command: ["sleep", "5"] } }   # or call /shutdown to stop the listener early
  ```
- **App side (per framework):** Spring Boot — register a `ContextClosedEvent`/`gracefulshutdown` callback, set `server.shutdown=graceful` + `spring.lifecycle.timeout-per-shutdown-phase`; FastAPI/Uvicorn — `--timeout-graceful-shutdown`; Go `net/http` — `http.Server` with `Shutdown(ctx)` on SIGTERM; Express — `server.close()` on SIGTERM; ASP.NET — `IHostApplicationLifetime.ApplicationStopping`; Python workers (Celery) — `--without-heartbeat` handling + `warm_shutdown`; C++ — trap SIGTERM, stop accept loop, join worker threads. On any framework: close DB pools, MQ consumers, and schedulers in the shutdown hook BEFORE exiting.
- **Startup:** if the app is slow to serve (JVM warmup, large model load), add a `startupProbe` (high `failureThreshold`) so liveness does not kill it during boot; keep `livenessProbe` `initialDelaySeconds` modest once `startupProbe` succeeds.

### What is NOT a statelessness violation (do not over-rewrite)

- A read-only local cache that is cheap to rebuild and tolerates staleness (e.g. a small config parsed on startup) — blue, leave it.
- An app that genuinely must be single-instance — keep `replicas: 1` (or a `StatefulSet` with ordinal 0) rather than inventing leader election; note in `risks[]`.
- A worker/CLI that pulls one job and exits (not a long-running server) — no probe/lifecycle needed; note it.

## Observability (logs / metrics / traces)

A cloud-native app is a black box unless it emits the three signals. Health endpoints (rule 3) cover liveness; the rest is additive and belongs in the source via `items[]`/`build_changes`, plus an optional scrape/ServiceMonitor `creates[]`.

- **Logs — event streams, not files.** Write structured JSON to **stdout/stderr** only (never local log files — the container filesystem is ephemeral and the platform aggregates stdout). Each log line carries `timestamp`, `level`, `message`, `trace_id`/`span_id`, and request-scoped fields. Adjust the existing logger config (Logback `console` appender JSON-encoding, Python `logging` with a JSON formatter to `stdout`, Go `slog`/zap to stdout, Pino/Morgan, Serilog console, Monolog php://stdout, Ruby `Logger`+$stdout) — this is usually a `build_changes` config switch, sometimes an `items[]` formatter change. Drop file appenders, rolling-file handlers, and writes to `/var/log`.
- **Metrics — expose `/metrics`.** Expose a Prometheus scrape endpoint (`/metrics` or `/actuator/prometheus`) with core RED/USE signals: request count, error count, latency histogram (per route), in-flight requests; plus downstream-dependency latency/errors and queue depth. On TKE collect via the **TMP** (Tencent Cloud Monitor) Prometheus agent + a `ServiceMonitor`/pod annotation. Emitting the endpoint is the source change; the scrape config is an optional `creates[]` (`kind: configmap` or a ServiceMonitor YAML). Do NOT scrape an app that has no `/metrics` — add the endpoint first.
- **Traces — OpenTelemetry, trace context propagated across calls.** Add the OTel SDK + an exporter (OTLP to the cluster collector; on TKE → TMP/CLS trace backend), and ensure trace context is injected into outbound HTTP/gRPC/MQ calls and extracted on inbound. Keep logs and metrics correlated by `trace_id`.

### Per-language observability defaults

| language | structured logs (stdout) | metrics (/metrics) | tracing (OTel) |
|---|---|---|---|
| Java (JVM) | Logback JSON encoder → stdout | `spring-boot-starter-actuator` + `micrometer-registry-prometheus` → `/actuator/prometheus` | `opentelemetry-javaagent` (auto) or OTel SDK; trace context via `MicrometerTracing` |
| Python | `logging` + JSON formatter → `sys.stdout` | `prometheus-client` → `/metrics` (FastAPI: `starlette-exporter`) | `opentelemetry-sdk` + OTel instrumentation (FastAPI/requests) |
| Go | `log/slog` or zap → stdout | `prometheus/client_golang` → `/metrics` | `otelgo` auto-instrumentation |
| Node.js/TS | Pino (JSON) → stdout | `prom-client` → `/metrics` | `@opentelemetry/sdk-node` auto-instrumentation |
| C#/.NET | Serilog JSON console sink | `prometheus-net.AspNetCore` → `/metrics` | `OpenTelemetry.*` auto-instrumentation |
| C++ | spdlog (JSON fmt) → stdout | `prometheus-cpp` → `/metrics` | `opentelemetry-cpp` |
| PHP | Monolog JSON handler → `php://stdout` | `promphp/prometheus_client` → `/metrics` | `opentelemetry-php` auto-instrumentation (FrankenPHP) |
| Ruby | `Logger` + JSON formatter → `$stdout` | `prometheus-client` → `/metrics` | `opentelemetry-ruby` |

> On TKE, point the metrics remote-write / scrape at **TMP** (Tencent Cloud Monitor) and traces at the CLS trace backend. The endpoint lives in the app; the collection is platform config.

## Outbound resilience (dependencies outside the app)

Cloud-native networks are unreliable — a containerized app's calls to its DB, downstream HTTP services, and third-party APIs will fail and retry. This applies to a containerized monolith too, not only split services. Wrap every outbound dependency:

- **Timeout** on every outbound call (HTTP client, DB driver, MQ publish) — never block indefinitely. Pick a value per call class (e.g. 2–5s for a quick read API, longer for a batch).
- **Retry with backoff + jitter**, capped (e.g. 3 attempts, exponential). Retries are only safe if the call is **idempotent** (GET, or a write with an idempotency key) — retrying a non-idempotent POST without a key can duplicate side effects. Add an idempotency key for writes.
- **Circuit breaker** for each dependency — open after a threshold of failures, half-open probe, fail fast while the dependency is down. Prevents thread/connection exhaustion cascading into the caller.
- **Graceful degradation** — when a non-critical dependency is unavailable, return a fallback/default rather than 500 (e.g. stale cache, a default config, skip an enrichment step), so a downstream outage does not take the whole request path down.

Per-language libs: Java Resilience4j / Spring Retry; Python `tenacity` + `httpx` timeouts + circuit (`pybreaker`); Go `failsafe-go`/`sre-breaker`; Node `cockatiel`/`opossum`; .NET Polly; C++ custom (libcurl + retry); PHP Guzzle middleware; Ruby `faraday-retry`/`circuitbox`. These are `items[]` changes on the call sites (the source files exist) and `build_changes` for the client/dependency additions.

## Per-language Dockerfile patterns (multi-stage)

| language | builder stage | build command | artifact | runtime base | entrypoint | health endpoint |
|---|---|---|---|---|---|---|
| **Java/Maven** (JVM; Kotlin/Scala same artifacts) | `maven:3.9-eclipse-temurin-21` (or `-17`) | `mvn -q -o package -DskipTests` (or `-B`); offline preferred (`-o`) | `target/*.jar` | `eclipse-temurin:21-jre` (slim) | `java -jar /app/app.jar` | `/actuator/health` (Spring Boot; add `spring-boot-starter-actuator`) |
| **Java/Gradle** | `gradle:8-jdk21` | `./gradlew -q bootJar` | `build/libs/*.jar` | `eclipse-temurin:21-jre` | `java -jar /app/app.jar` | `/actuator/health` |
| **Python** | `python:3.12-slim` | `pip wheel . -w /wheels` (or `pip install --prefix=/install .`) | `/install` or `/wheels` | `python:3.12-slim` | `python -m <module>` / `uvicorn app:main --host 0.0.0.0 --port ${PORT:-8080}` | `/health` (FastAPI: add `@app.get("/health")`) |
| **Go** | `golang:1.22` | `CGO_ENABLED=0 go build -o /out/app ./...` | `/out/app` (static binary) | `gcr.io/distroless/static` or `alpine:3.19` | `/app/app` | `/healthz` (add `http.HandleFunc("/healthz", ...)`) |
| **Node.js / TypeScript** | `node:20` | `npm ci && npm run build` (tsc) | `dist/` | `node:20-slim` | `node dist/server.js` | `/healthz` (Express: `app.get('/healthz', ...)`) |
| **C# / .NET** | `mcr.microsoft.com/dotnet/sdk:8.0` | `dotnet publish -c Release -o /out` | `/out/` | `mcr.microsoft.com/dotnet/aspnet:8.0` | `/app/<App>.dll` (or `dotnet <App>.dll`) | `/health` (ASP.NET Core: `MapHealthChecks`) |
| **C++** | build image with the toolchain (gcc/clang + cmake) | `cmake --build build --config Release` | `build/app` | `alpine:3.19` (+ runtime libs) or distroless | `/app/app` | `/healthz` (add an HTTP endpoint, e.g. via a tiny httplib) |
| **PHP** | `composer:2` (for deps) + `php:8.3-cli` build | `composer install --no-dev --classmap-authoritative` | app + `vendor/` | `php:8.3-fpm-alpine` (behind nginx) or `php:8.3-alpine` (FrankenPHP) | `php-fpm` / `frankenphp` | `/health` (add a route) |
| **Ruby** | `ruby:3.3` | `bundle install --without development test` | app + `gems` | `ruby:3.3-slim` | `bundle exec puma -p ${PORT:-8080}` | `/health` (Rails: a health controller) |

Builder/runtime stages use `FROM ... AS builder`, `COPY --from=builder /artifact /app/artifact`. Set a non-root `USER` (e.g. `USER 1000` / `USER nobody`). Add `EXPOSE ${PORT:-8080}`. Add `HEALTHCHECK CMD` calling the health endpoint with `wget`/`curl` available in the runtime image (for distroless, prefer K8s probes over an in-image `HEALTHCHECK`).

### .dockerignore (out of band — note in plan, not a create)

Tell the user (not emitted by tmb) to add a `.dockerignore` excluding `.git`, `.tmb/`, `node_modules/`, `target/`, `build/`, `dist/`, `__pycache__/`, `*.pyc`, `.env`. Keeps build context small and prevents leaking secrets from a local `.env` into the image layer cache.

## docker-compose.yml (local multi-service)

```
services:
  app:
    build: { context: ., dockerfile: Dockerfile }
    ports: ["${PORT:-8080}:${PORT:-8080}"]
    environment:
      PORT: ${PORT:-8080}
      DB_URL: ${DB_URL}
      TENCENTCLOUD_SECRET_ID: ${TENCENTCLOUD_SECRET_ID}   # from .env, never literal
      TENCENTCLOUD_SECRET_KEY: ${TENCENTCLOUD_SECRET_KEY}
      COS_REGION: ${COS_REGION:-ap-guangzhou}
    depends_on: [db]
    healthcheck:
      test: ["CMD", "wget", "-qO-", "http://localhost:${PORT:-8080}/actuator/health"]
      interval: 10s; timeout: 3s; retries: 5
```
Never inline a secret value; reference `${VAR}` sourced from a gitignored `.env`.

## TKE (Kubernetes) manifests

### Deployment + Service (one per service)
```
apiVersion: apps/v1
kind: Deployment
metadata: { name: order-svc, namespace: prod, labels: { app: order-svc } }
spec:
  replicas: 2
  selector: { matchLabels: { app: order-svc } }
  template:
    metadata: { labels: { app: order-svc } }
    spec:
      containers:
      - name: order-svc
        image: ccr.ccs.tencentyun.com/<ns>/order-svc:1.0.0   # TCR, never :latest in prod
        ports: [{ containerPort: 8080 }]
        env:
        - { name: PORT, value: "8080" }
        - { name: DB_URL, valueFrom: { secretKeyRef: { name: order-svc-secret, key: db-url } } }
        - { name: TENCENTCLOUD_SECRET_ID, valueFrom: { secretKeyRef: { name: tencent-secret, key: SecretId } } }
        - { name: TENCENTCLOUD_SECRET_KEY, valueFrom: { secretKeyRef: { name: tencent-secret, key: SecretKey } } }
        - { name: COS_REGION, value: "ap-guangzhou" }
        livenessProbe: { httpGet: { path: /actuator/health, port: 8080 }, initialDelaySeconds: 30, periodSeconds: 10 }
        readinessProbe: { httpGet: { path: /actuator/health, port: 8080 }, initialDelaySeconds: 5, periodSeconds: 5 }
        resources: { requests: { cpu: 100m, memory: 256Mi }, limits: { cpu: 500m, memory: 512Mi } }
---
apiVersion: v1
kind: Service
metadata: { name: order-svc, namespace: prod }
spec:
  selector: { app: order-svc }
  ports: [{ port: 80, targetPort: 8080 }]   # ClusterIP by default
```

### Secret (the values are base64-encoded, not literal in `env`; still prefer `kubectl create secret` / TKE console so the manifest holds no secret material)
```
apiVersion: v1
kind: Secret
metadata: { name: tencent-secret, namespace: prod }
type: Opaque
stringData: {}   # do NOT commit values here; create out-of-band: kubectl create secret generic tencent-secret ...
```
> Emit the Secret object **empty** (`stringData: {}` or omit it) with a comment instructing out-of-band creation. Never put a real secret value in a committed manifest.

### ConfigMap (non-secret config), Ingress (if public), HPA (autoscaling)
- `ConfigMap`: region names, log levels, feature flags — referenced via `env.valueFrom.configMapKeyRef` or a mounted volume.
- `Ingress` (TKE Ingress Controller / CLB-backed): host → service for public endpoints; TLS from a cert.
- `HorizontalPodAutoscaler`: `minReplicas`/`maxReplicas`/CPU target for scale-to-traffic services.

## Build & test (for the heal/agent loop)

- Build the image: `docker build -t ccr.ccs.tencentyun.com/<ns>/<svc>:<tag> .` (requires Docker; the verify gate is structural unless `TMB_BUILD=docker` is set).
- Validate manifests structurally: `kubectl apply --dry-run=client -f k8s/` (if `kubectl` available) or `kubeval`/`kubeconform`. The verify script does stdlib YAML structural checks without external tools.
- Local multi-service smoke: `docker compose up --build` then hit the health endpoint.

## Grading (blue/green/red)

### Blue (keep verbatim)
- An existing `Dockerfile`/manifest that already follows the hard rules (TCR image, no literal secrets, probes present) — verify only.

### Green (auto-create / auto-convert)
- New `Dockerfile` (multi-stage per language table) — `creates[]`.
- New `docker-compose.yml` referencing `.env` — `creates[]`.
- New TKE `Deployment`+`Service`+`ConfigMap`+`Secret`(empty)+`Ingress`+`HPA` — `creates[]` (include `livenessProbe`+`readinessProbe`, `startupProbe` for slow starts, `lifecycle.preStop` + `terminationGracePeriodSeconds`).
- 12-factor externalization in an existing config file (`application.yml`: `server.port → ${PORT:8080}`, `spring.datasource.url → ${DB_URL}`; `.env`: add `TENCENTCLOUD_SECRET_*`, `COS_REGION`; `settings.py`/`config.py`: read `os.environ[...]`) — `build_changes` (these files exist in source) and/or `items` on the config file.
- Stateless & lifecycle rewrites on existing source: in-process session → Redis session store; local file upload → COS; in-memory cache → Redis; process-local lock → distributed lock; in-process scheduler under `replicas: N` → ShedLock/leader/TKE CronJob; enable graceful-shutdown config (`server.shutdown=graceful` etc.); daemon/background fork → foreground. These are `items[]` (the source files exist) or `build_changes` for the config knobs.

### Red (manual — preserve + `tmb-uncertain`)
- A service that cannot expose a health endpoint (legacy daemon with no HTTP listener) — keep, add `tmb-uncertain`, manual probe strategy (TCP probe or custom sidecar).
- A build that requires network access at runtime / non-reproducible environment — flag; manual base-image strategy.
- Stateful service needing PersistentVolume + careful migration (DB, message broker) — emit a `StatefulSet` skeleton but mark the data-migration `tmb-uncertain`; manual cutover.
- Windows-only / .NET Framework container that is not .NET 8 cross-platform — keep on a Windows node pool or rewrite; `tmb-uncertain`.
- A legacy daemon that cannot run in the foreground (forks into background, requires an init/supervisor) — flag; manual foreground-mode adaptation; `tmb-uncertain`.
- A scheduler that cannot be deduplicated (no lock provider, cannot move to TKE CronJob) — pin the service to `replicas: 1` or `StatefulSet` ordinal 0; note the single-instance constraint in `risks[]`.

## Red-flag items (manual)

| legacy daemon with no HTTP listener | TCP probe / custom sidecar; `tmb-uncertain` |
| non-reproducible build (network at runtime) | manual base-image; `tmb-uncertain` |
| stateful service (DB/broker) needing PV + data migration | `StatefulSet` skeleton + manual cutover; `tmb-uncertain` |
| Windows-only / .NET Framework container | Windows node pool or rewrite; `tmb-uncertain` |
| legacy daemon that cannot run in the foreground | manual foreground adaptation; `tmb-uncertain` |
| in-process scheduler that cannot be deduplicated | `replicas: 1` / `StatefulSet` ordinal 0; note in `risks[]`; `tmb-uncertain` |

Preserve each red item verbatim/structurally and add `tmb-uncertain` above it; never force a wrong containerization.