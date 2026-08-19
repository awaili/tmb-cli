# containerize-tencent -- target specifics

Containerize an application (or each already-split service) onto Tencent TKE with TCR images. Additive: emits `Dockerfile` / `docker-compose.yml` / k8s manifests; the only source changes are 12-factor config externalization.

## Target

Tencent **TKE** (Kubernetes) for orchestration + **TCR** (Tencent Container Registry) for images. One container image per service, multi-stage build, slim runtime base, non-root user, health probes. Behavior preserved.

## Hard rules (verify gate)

1. Images → TCR (`ccr.ccs.tencentyun.com/<ns>/<repo>:<tag>` or `tcr-<region>.tencentyun.com/<ns>/<repo>:<tag>`).
2. No literal secrets (`SecretId`/`SecretKey`/`TENCENTCLOUD_SECRET_KEY=<value>`/DB password) in any Dockerfile/manifest/compose — inject via K8s `Secret` + `secretKeyRef`, or `${VAR}` from a gitignored `.env`.
3. `livenessProbe` + `readinessProbe` on the framework health endpoint. Add a `startupProbe` for slow-starting apps (large warmup) so liveness does not kill the Pod during boot.
4. 12-factor: ports/DB url/region/credentials externalized to env; identical image across environments.
5. Stateless process: with `replicas: N`, no state may live only in-process or on the container's local disk (see "Stateless & lifecycle" below). Verify warns on an in-process scheduler under multi-replica without a lock.
6. Foreground process: PID 1 is the app itself — never `nohup`/daemon/supervisor that backgrounds it.
7. Graceful shutdown: on `SIGTERM`, stop accepting new requests → drain in-flight → release pools/consumers/schedulers → exit, bounded by `terminationGracePeriodSeconds`; add a `preStop` hook where the framework does not stop the listener on SIGTERM.

## Stateless & lifecycle (beyond config)

A containerized app with `replicas: N` must shed in-process and on-disk state and cooperate with the container lifecycle. When the source already does this correctly, leave it (blue); otherwise a `green` `items[]` rewrite or a `build_changes` config switch.

| in-process / on-disk state | cloud-native replacement |
|---|---|
| HTTP session (in-memory) | TencentDB for Redis (session store) |
| uploaded files to local `uploads/`/`data/` | Tencent COS |
| files/logs to `/tmp` or local log files | stdout/stderr (logs); COS/Redis (any state) — `/tmp` is ephemeral |
| in-memory cache (`static` map, in-process `@Cacheable`) | TencentDB for Redis |
| process-local lock (`synchronized`, file lock) | distributed lock (Redis) |
| in-process scheduler (`@Scheduled`, Quartz, Celery beat, APScheduler, Sidekiq cron, Hangfire, robfig/cron, Laravel scheduler) | ShedLock / leader election to run on one replica; OR move to a TKE `CronJob`; OR `replicas: 1`. **Do not leave an in-process scheduler unchanged under `replicas: N`** — it fires on every replica |
| host-local singleton / sequence generator | DB/Redis-backed equivalent |

Per-language distributed-lock / scheduler-dedup: Java ShedLock; Python `redis.lock`/`pottery`; Go `redsync`; Node `redlock`; .NET `RedLock.net`/`DistributedLock`; PHP `php-lock/lock`; Ruby `redis-rb` lock / `sidekiq-unique-jobs`; C++ `redis++` lock.

Graceful shutdown — concrete:
- K8s: `terminationGracePeriodSeconds` ≥ longest in-flight request/job; `lifecycle.preStop` (`sleep 5` or call a stop-listener endpoint) to cover the deregistration race.
- App (per framework): Spring `server.shutdown=graceful` + `spring.lifecycle.timeout-per-shutdown-phase` + `ContextClosedEvent` close pools/consumers/schedulers; FastAPI/Uvicorn `--timeout-graceful-shutdown`; Go `http.Server.Shutdown(ctx)` on SIGTERM; Express `server.close()`; ASP.NET `IHostApplicationLifetime.ApplicationStopping`; Celery warm shutdown; C++ trap SIGTERM, stop accept, join workers. Close DB pools + MQ consumers + schedulers in the shutdown hook before exit.
- Startup: slow app → `startupProbe` (high `failureThreshold`) gates liveness during boot.

## Per-language Dockerfile (multi-stage)

| language | builder | build cmd | artifact | runtime base | entrypoint | health |
|---|---|---|---|---|---|---|
| Java/Maven (Kotlin/Scala same) | `maven:3.9-eclipse-temurin-21` | `mvn -q -o package -DskipTests` | `target/*.jar` | `eclipse-temurin:21-jre` | `java -jar /app/app.jar` | `/actuator/health` (Spring Boot actuator) |
| Java/Gradle | `gradle:8-jdk21` | `./gradlew -q bootJar` | `build/libs/*.jar` | `eclipse-temurin:21-jre` | `java -jar /app/app.jar` | `/actuator/health` |
| Python | `python:3.12-slim` | `pip wheel . -w /wheels` | `/install` | `python:3.12-slim` | `uvicorn app:main --host 0.0.0.0 --port ${PORT:-8080}` | `/health` (FastAPI) |
| Go | `golang:1.22` | `CGO_ENABLED=0 go build -o /out/app ./...` | `/out/app` | `distroless/static` / `alpine:3.19` | `/app/app` | `/healthz` |
| Node.js/TS | `node:20` | `npm ci && npm run build` | `dist/` | `node:20-slim` | `node dist/server.js` | `/healthz` (Express) |
| C#/.NET | `sdk:8.0` | `dotnet publish -c Release -o /out` | `/out/` | `aspnet:8.0` | `dotnet <App>.dll` | `/health` (MapHealthChecks) |
| C++ | gcc/clang+cmake | `cmake --build build --config Release` | `build/app` | `alpine:3.19` (+libs) | `/app/app` | `/healthz` |
| PHP | `composer:2`+`php:8.3-cli` | `composer install --no-dev` | app+`vendor/` | `php:8.3-fpm-alpine` | `php-fpm` | `/health` |
| Ruby | `ruby:3.3` | `bundle install --without development test` | app+gems | `ruby:3.3-slim` | `bundle exec puma -p ${PORT:-8080}` | `/health` |

Multi-stage: `FROM <builder> AS builder` → `COPY --from=builder <artifact> /app/`. Set `USER 1000`/`nobody`, `EXPOSE ${PORT:-8080}`, `HEALTHCHECK CMD` (or rely on K8s probes for distroless).

## TKE manifests (one set per service)

- `Deployment`: `image: ccr.ccs.tencentyun.com/<ns>/<svc>:<tag>`, `replicas: 2`, env from `secretKeyRef` (DB url, SecretId, SecretKey) + literal non-secret env (PORT, COS_REGION), `livenessProbe`/`readinessProbe` on health endpoint, `resources` requests/limits.
- `Service`: ClusterIP, `targetPort` = container port.
- `Secret`: emit **empty** (`stringData: {}`) with a comment to create out-of-band (`kubectl create secret ...`) — never commit secret values.
- `ConfigMap`: non-secret config (region, log level).
- `Ingress`: public host → service (if public-facing); TLS from cert.
- `HPA`: autoscaling for variable-traffic services.

## docker-compose.yml (local)

`build: { context: ., dockerfile: Dockerfile }`, `ports`, `environment:` referencing `${VAR}` (from gitignored `.env`), `healthcheck`, `depends_on`. Never inline a secret value.

## .dockerignore (note in plan; user adds)

Exclude `.git`, `.tmb/`, `node_modules/`, `target/`, `build/`, `dist/`, `__pycache__/`, `.env`.

## Grading

### Blue (keep verbatim)
- Existing Dockerfile/manifest already following the hard rules — verify only.

### Green (auto-create / auto-convert)
- New `Dockerfile` / `docker-compose.yml` / k8s manifests — `creates[]` (include probes, `startupProbe` for slow starts, `lifecycle.preStop` + `terminationGracePeriodSeconds`).
- 12-factor externalization in existing config files — `build_changes`/`items`.
- Stateless & lifecycle rewrites on existing source: in-process session → Redis; local file upload → COS; in-memory cache → Redis; process-local lock → distributed lock; in-process scheduler under `replicas: N` → ShedLock/leader/TKE CronJob; graceful-shutdown config; daemon → foreground — `items[]`/`build_changes`.

### Red (manual — preserve + `tmb-uncertain`)
- Legacy daemon with no HTTP health endpoint — TCP probe / sidecar; `tmb-uncertain`.
- Non-reproducible build (network at runtime) — manual base-image; `tmb-uncertain`.
- Stateful service needing PV + data migration — `StatefulSet` skeleton + manual cutover; `tmb-uncertain`.
- Windows-only / .NET Framework container — Windows node pool or rewrite; `tmb-uncertain`.
- Legacy daemon that cannot run in the foreground — manual foreground adaptation; `tmb-uncertain`.
- In-process scheduler that cannot be deduplicated — `replicas: 1` / `StatefulSet` ordinal 0; note in `risks[]`; `tmb-uncertain`.

## Build & test

- `docker build -t ccr.ccs.tencentyun.com/<ns>/<svc>:<tag> .` (Docker required; verify is structural unless `TMB_BUILD=docker`).
- `kubectl apply --dry-run=client -f k8s/` (if kubectl available); else stdlib YAML structural checks.
- `docker compose up --build` + hit the health endpoint for local smoke.

## Red-flag items (manual)

| legacy daemon, no HTTP listener | TCP probe / sidecar; `tmb-uncertain` |
| non-reproducible build (network at runtime) | manual base-image; `tmb-uncertain` |
| stateful service needing PV + data migration | `StatefulSet` skeleton + manual cutover; `tmb-uncertain` |
| Windows-only / .NET Framework container | Windows node pool or rewrite; `tmb-uncertain` |
| legacy daemon that cannot run in the foreground | manual foreground adaptation; `tmb-uncertain` |
| in-process scheduler that cannot be deduplicated | `replicas: 1` / `StatefulSet` ordinal 0; note in `risks[]`; `tmb-uncertain` |

Preserve each red item and add `tmb-uncertain` above it; never force a wrong containerization.