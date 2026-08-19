# 04b — Create phase prompt (net-new file)

> Output: **the full content of a brand-new file only**. Used for additive artifacts the source tree does not contain (Dockerfile, docker-compose, k8s manifests, an extracted service module, an API contract, a shared library, a ConfigMap). The strictest output discipline.

## Placeholders

- `{{DOMAIN_GUIDE}}` — domain guide (base cross-cutting guide + per-language guide if applicable)
- `{{TARGET}}` — target description
- `{{FILE_PATH}}` / `{{LANGUAGE}}` / `{{KIND}}` (containerfile | compose | k8s-manifest | service-module | contract | shared-lib | configmap)
- `{{CHANGE_SPEC}}` — what this new file must contain / accomplish (from plan.json `creates[]`)
- `{{GLOBAL_CONVENTIONS}}` — global conventions (region / credentials / image registry / naming / build commands, from build_changes + the skill's hard rules)

## Body

Generate the file below as a **complete, brand-new file**. The file does not exist in the source tree — there is no original to preserve; emit the full file from the spec.

Domain guide:
{{DOMAIN_GUIDE}}

Target: {{TARGET}}
File: {{FILE_PATH}}
Language: {{LANGUAGE}}　Kind: {{KIND}}

What this file must contain (CHANGE_SPEC):
{{CHANGE_SPEC}}

Global conventions (hard rules — obey unconditionally):
{{GLOBAL_CONVENTIONS}}

Output rules (inviolable; violation invalidates the output):

1. **Emit only the complete file content**, first line to last. No ``` fences, no preface/explanation/summary, no diff markers, no ellipsis (`...`), no `/* rest omitted */` — regardless of size.
2. **Match the kind:**
   - `containerfile`: a multi-stage `Dockerfile`. Builder stage runs the language build (use the exact build command/artifact path from the domain guide and the project's build system); runtime stage copies only the build artifact onto a slim runtime base image aligned to the language version; set `ENTRYPOINT`/`CMD`; add a `HEALTHCHECK` hitting the framework's health endpoint; a non-root `USER`; and a lean `.dockerignore` is out-of-scope here (emit only the Dockerfile). Never `RUN` a build that needs network at runtime; never bake credentials into any `ENV`/`ARG`/`COPY`.
   - `compose`: a `docker-compose.yml` (services + their build context, ports, env via `${VAR}` referencing a `.env`, healthchecks, depends_on). No literal secrets — reference env / secrets files.
   - `k8s-manifest`: one or more YAML docs (Deployment + Service, plus ConfigMap/Secret/Ingress/HPA as the spec requires). Image MUST be a Tencent TCR reference (`ccr.ccs.tencentyun.com/<ns>/<repo>:<tag>` or a region TCR endpoint). Credentials/DB passwords come from `Secret` + `env.valueFrom.secretKeyRef` or runtime env — **never** a literal value in the manifest. Add `livenessProbe`/`readinessProbe` on the framework health endpoint (add a `startupProbe` for a slow-starting app); add a `lifecycle.preStop` hook + `terminationGracePeriodSeconds` for graceful shutdown; set `resources` requests/limits; set `replicas` per spec. Set a non-root `USER` in the Dockerfile, not here.
   - `service-module`: the extracted service's own build file (pom.xml / package.json / go.mod / requirements.txt / CMakeLists.txt / *.csproj) plus its entrypoint source file(s), self-contained (own deps, own config). No import of a sibling service's package.
   - `contract`: an OpenAPI YAML or gRPC `.proto` describing the service's exposed API (paths/messages, request/response schemas, auth). Stable public contract; no implementation.
   - `shared-lib`: a reusable library module (own build file + source) holding code shared across services — not a service, no entrypoint.
   - `configmap`: a K8s `ConfigMap` YAML of non-secret config.
3. **Apply the domain guide's patterns** for the target language/runtime exactly — base images, build commands, artifact paths, probe endpoints, image registry naming. Do not invent non-existent base images, SDK packages, or Tencent products.
4. **Zero literal secrets, unconditional.** No `SecretId`/`SecretKey`/`TENCENTCLOUD_SECRET_KEY=<value>`/DB password literals anywhere in the output — not in `ENV`, `ARG`, manifest `env.value`, or compose. Use env-var references (`${VAR}`), `secretKeyRef`, or runtime injection. A literal secret trips the verify gate.
5. **12-factor config:** externalize anything that varies by environment (ports, DB url, region, credentials) to env; the file references the env var, never hardcodes the value.
6. Stable, idiomatic output for the file type. No trailing commentary.

Output: the full file content, with no additional text.