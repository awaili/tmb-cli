# onprem-to-tencent -- target specifics

Re-platform a self-hosted middleware application onto Tencent Cloud managed services. Data-plane client libs usually stay the same -- only endpoint/credentials/region retarget. Swap to a Tencent SDK only for COS and control-plane.

## Target

Tencent Cloud managed services: self-hosted MySQL/PG → TencentDB for MySQL / TDSQL PG (client lib unchanged; URL/creds/region); Kafka → CKafka (kafka-clients/kafka-python/librdkafka unchanged; bootstrap + SASL); Redis → TencentDB for Redis (jedis/lettuce/redis-py unchanged); ES → Tencent Cloud ES (client unchanged; endpoint); object store → COS (SDK swap); LB/CDN → CLB/CDN (control-plane only).

## Grading

Blue = middleware whose client lib + behavior are unchanged (Kafka/Redis/ES → just re-point); Green = endpoint/credential/region retarget, COS SDK swap, Oracle/MySQL → TencentDB connection change; Red = self-hosted features with no managed equivalent, custom middleware behavior not supported by the managed service.

## Retarget rules (where the endpoint actually lives)

Connection endpoints/credentials/regions must be retargeted on the file where they actually live in the source -- the engine only materializes build_changes for files that exist in the source tree; build_changes for non-existent files are silently dropped.

- Externalized to config (application.yml/.env/settings.py/kafka.properties/CMake config) -> build_change on that existing config file.
- Hardcoded inline in source code (e.g. `p.put("bootstrap.servers", "localhost:9092")` in a `.java`, a `host="127.0.0.1"` literal in a `.py`, a broker URL in `.cpp`) -> build_change (or item) on THAT source file, editing the inline literal to the Tencent managed-service endpoint + auth. Never invent a new config file that doesn't exist in source just to hold the retarget.
- Kafka -> CKafka: `bootstrap.servers` -> CKafka VPC endpoint; add `security.protocol` = SASL_PLAINTEXT/SASL_SSL, `sasl.mechanism` = PLAIN/SCRAM-SHA-512, and jaas username/password. Apply on the file containing the bootstrap literal.
- Redis/ES/TencentDB: same rule -- retarget the host/URL literal where it is declared inline, or the config file that already holds it.

## Build & test

Build per language; connectivity tests to each managed service (CKafka, Redis, TencentDB, COS STS round-trip); behavior parity vs the self-hosted baseline.

## Red-flag items (manual)

| self-hosted feature with no managed equivalent | keep on self-hosted or redesign |
| custom middleware behavior unsupported by managed service | redesign or keep custom |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++), `# tmb-uncertain: <reason>` (Python) above it; never force-convert.
