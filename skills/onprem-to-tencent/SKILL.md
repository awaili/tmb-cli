---
name: onprem-to-tencent
description: This skill should be used when the user asks to "re-platform onto Tencent Cloud", "move self-hosted middleware to managed services", "migrate on-prem to TencentDB/CKafka/COS", or mentions self-hosted MySQL/PG/Kafka/Redis/ES/RabbitMQ/MongoDB/Memcached/MinIO/Celery/ClickHouse/object-store with a Tencent Cloud managed-service target. Mostly endpoint/credentials retarget with the existing client lib; SDK swap only for COS and control-plane.
version: 0.1.0
recipe: onprem-to-tencent
target: Tencent Cloud managed services + TencentDB
domain_guide: [domains/java.md, domains/python.md, domains/cpp.md]
scope: [application]
intensity: light
languages: [java, python, cpp]
---

# onprem-to-tencent

Re-platform a self-hosted middleware application onto Tencent Cloud managed services. Data-plane client libs usually stay the same -- only endpoint/credentials/region retarget. Swap to a Tencent SDK only for COS and control-plane.

## When to use

- An on-prem app using self-hosted middleware (MySQL/PG/Kafka/Redis/ES/object store/LB/CDN) moving to Tencent Cloud managed services.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The CLI injects the matching `../../domains/{java,python,cpp}.md` per file language. Each guide has an `onprem-to-tencent` mapping table; specifics in `references/details.md`.

1. **Assess** -- scan for self-hosted connection endpoints/hosts + middleware clients; grade blue/green/red.
2. **Plan** -- emit plan.json; connection retarget goes in build_changes on files that EXIST in the source tree, not items; COS SDK swap as items. If the endpoint/credentials are hardcoded inline in a source file (not externalized to application.yml/.env/settings.py/kafka.properties/CMake config), emit a build_change on THAT source file to retarget the inline literal -- never invent a new config file that doesn't exist in source (the engine drops build_changes for non-existent files, so such retargets silently never happen).
3. **Transform** -- retarget endpoints/credentials/region to Tencent managed services; swap to COS SDK where object storage is used; keep other client libs.
4. **Heal** -- feed connectivity/build errors back; never point back at self-hosted hosts.
5. **Report** -- blue/green/red counts + self-hosted-endpoint scan (config should have none left).

## Verification

Run `scripts/verify.py <output-dir>` -- scans config for leftover self-hosted endpoints (localhost/127.0.0.1/10.*/192.168.*/172.16-31.*) and confirms Tencent region/credentials present. Connectivity tests in `references/details.md`.

## Resources

- `references/details.md` -- self-hosted → managed mapping, build & test, red-flag items.
- `scripts/verify.py` -- self-hosted-endpoint + Tencent-config scanner.
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/{java,python,cpp}.md` -- onprem-to-tencent mapping tables (java/python/cpp).
- `../../prompts/` -- the shared phase engine (`00`-`06`).
