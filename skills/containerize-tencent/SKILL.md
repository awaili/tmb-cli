---
name: containerize-tencent
description: This skill should be used when the user asks to "containerize an app", "write a Dockerfile", "dockerize", "build a container image", "deploy to TKE / Kubernetes", "produce k8s manifests", or mentions packaging an application (Java/Python/Go/Node/.NET/C++/PHP/Ruby) into a container and deploying onto Tencent TKE with TCR images. It is additive — it emits net-new Dockerfile/docker-compose/k8s manifests, externalizes config to env (12-factor), and makes the app cloud-native-ready: stateless (session/cache/locks/uploads/schedulers leave the process), graceful shutdown, health probes, and observability (stdout logs + /metrics + tracing) are addressed on top of the packaging. It does not rewrite core business logic. Pair with monolith-to-microservices when also splitting.
version: 0.1.0
recipe: containerize-tencent
target: Tencent TKE (Kubernetes) + TCR (Container Registry)
base_guide: domains/container.md
domain_guide: [domains/java.md, domains/python.md, domains/cpp.md, domains/go.md, domains/javascript.md, domains/csharp.md, domains/php.md, domains/ruby.md]
scope: [application]
intensity: medium
languages: [java, python, cpp, go, javascript, csharp, php, ruby]
---

# containerize-tencent

Wrap an application (or each already-split service) into a reproducible container image and a Tencent TKE deployment. **Additive** — emits net-new `Dockerfile` / `docker-compose.yml` / k8s manifests; the only source-file changes are 12-factor config externalization. Pair with `monolith-to-microservices` when the app must also be split first.

## When to use

- An application (Java/Python/C++/Go/JS/C#/PHP/Ruby) needs container packaging + Tencent TKE deployment, with images in TCR.
- A monolith being "lifted into containers" before (or instead of) splitting.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The CLI injects `../../domains/container.md` (base, always) plus the matching `../../domains/<lang>.md` per file language. Container/orchestration artifacts are emitted as `creates[]` (net-new files); config externalization is `build_changes`/`items`.

1. **Assess** — scan for the build system (pom.xml / requirements.txt / go.mod / package.json / *.csproj / CMakeLists.txt / composer.json / Gemfile), language version, existing container artifacts (Dockerfile / docker-compose / k8s yaml — mark `Containerfile` / `Kubernetes manifest`), framework + health endpoint availability, current hardcoded ports/DB url/credentials. **Cloud-native readiness:** flag in-process state (HTTP session, local file uploads, `/tmp`/log files, in-memory cache, process-local locks) and in-process schedulers (`@Scheduled`/Quartz/Celery beat/APScheduler/Sidekiq/Hangfire/robfig/Laravel scheduler) that break under `replicas: N`; flag background/daemon forks (PID 1 must be the app); flag slow startup (→ needs `startupProbe`). Grade blue/green/red.
2. **Plan** — emit `plan.json`. `creates[]`: `Dockerfile` (multi-stage per `domains/container.md`), `docker-compose.yml`, `k8s/deployment.yaml` + `k8s/service.yaml` (+ ConfigMap/Secret/Ingress/HPA as needed) — with `livenessProbe`+`readinessProbe` (+ `startupProbe` for slow starts), `lifecycle.preStop` + `terminationGracePeriodSeconds`, non-root `USER`. `build_changes`/`items`: 12-factor externalization in existing config (`application.yml` / `.env` / `settings.py` / `config.py`): `server.port → ${PORT:8080}`, `DB url → ${DB_URL}`, add `TENCENTCLOUD_SECRET_*` + `COS_REGION`; **stateless & lifecycle rewrites** (session→Redis, uploads→COS, cache→Redis, lock→distributed lock, in-process scheduler under `replicas: N`→ShedLock/leader/TKE CronJob, graceful-shutdown config, daemon→foreground) per `domains/container.md` "Stateless & lifecycle"; **observability** (structured stdout logs, `/metrics`, OpenTelemetry traces) as `items[]`/`build_changes`. `services[]`: one entry per containerized service (often a single service; list each if multiple). `risks[]`: legacy daemon with no health endpoint, stateful service needing PV+data migration, Windows-only/.NET Framework, a daemon that cannot run in the foreground, a scheduler that cannot be deduplicated.
3. **Transform** — generate each `creates[]` file from `04b-create.md` (no original — full new file); rewrite config/source for 12-factor + statelessness + observability. Images → TCR; credentials via Secret/env, never literal; probes on the framework health endpoint.
4. **Heal** — feed `docker build` / `kubectl --dry-run` / structural-check errors back; never bake secrets into the image to clear an error.
5. **Report** — blue/green/red counts + the structural verify gate (Dockerfile present, Deployment+Service, TCR image, no literal secrets, liveness+readiness probes present; warnings for missing preStop, non-root USER, /metrics, and in-process schedulers under multi-replica).

## Verification

Run `scripts/verify.py <output-dir>` — stdlib-only structural gate: each service has a `Dockerfile`; k8s manifests contain a workload (Deployment/StatefulSet/DaemonSet) and a `Service`; every `image:` references TCR (`ccr.ccs.tencentyun.com` or `tcr-<region>`); no literal `SecretId`/`SecretKey`/`TENCENTCLOUD_SECRET_KEY=<value>`/DB password in any Dockerfile, manifest, or `.env`; **every workload has `livenessProbe`+`readinessProbe` (hard rule #3)**. Non-fatal warnings (exit code unchanged): a workload with no `lifecycle.preStop`, a Dockerfile with no non-root `USER`, no `/metrics` endpoint found, and an in-process scheduler keyword in source under `replicas>=2` with no distributed-lock/leader keyword (would fire on every Pod). Optional: set `TMB_BUILD=docker` to also run `docker build` per Dockerfile. Exit non-zero on any hard-rule violation.

## Resources

- `references/details.md` — per-language Dockerfile/build patterns, TKE manifest templates, TCR naming, probe endpoints, grading, red-flag items.
- `scripts/verify.py` — stdlib structural gate (Dockerfile / Deployment+Service / TCR image / no literal secrets).
- `assets/plan.example.json` — a concrete example `plan.json` for this recipe.
- `../../domains/container.md` — base guide (always injected): per-language patterns, compose, TKE manifests, hard rules.
- `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` — per-language build/SDK references (injected when transforming an existing source file).
- `../../prompts/` — the shared phase engine (`00`-`06`, `04b-create`).