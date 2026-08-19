# onprem-to-tencent -- target specifics

Re-platform a self-hosted middleware application onto Tencent Cloud managed services. Data-plane client libs usually stay the same -- only endpoint/credentials/region retarget. Swap to a Tencent SDK only for COS and control-plane.

## Target

Tencent Cloud managed services. Data-plane client libs usually stay the same -- only endpoint/credentials/region retarget; swap to a Tencent SDK only for COS and control-plane.

### Self-hosted → managed mapping (cross-language)

| Self-hosted | Tencent managed | what changes |
|---|---|---|
| MySQL / PG | TencentDB for MySQL / TDSQL PG | connection URL/creds/region; client lib unchanged |
| Kafka | CKafka | bootstrap endpoints + SASL; kafka-clients/kafka-python/librdkafka unchanged |
| Redis (standalone / sentinel / cluster) | TencentDB for Redis | host:port/creds; jedis/lettuce/redis-py unchanged; drop sentinel/cluster discovery → single host:port |
| Elasticsearch | Tencent Cloud ES | endpoint; ES client unchanged |
| RabbitMQ | TDMQ for RabbitMQ | host/vhost/user/password; amqp client unchanged |
| MongoDB | TencentDB for MongoDB | connection string; driver unchanged |
| Memcached | TencentDB for Redis | switch spymemcached → jedis/lettuce/redis-py (cache API swap) |
| Solr | Tencent Cloud ES | switch solrj → ES client; index mapping |
| ClickHouse | TencentCloud ClickHouse | host/port/creds; clickhouse-jdbc unchanged |
| object store / MinIO / S3-compatible | COS | SDK swap to cos SDK + bucket/region |
| NFS / local-disk file store | COS / CFS | file IO → cos SDK; small hot files keep local + CFS |
| ZooKeeper / Consul / Nacos | TSE / keep on TKE | registry endpoint retarget; curator/consul/nacos unchanged |
| Logstash / Kibana | CLS / Tencent Cloud ES | shipper output → CLS |
| Prometheus / Grafana | TMP + Grafana | remote-write endpoint → TMP |
| self-hosted SMS / mail relay | SMS / SES | switch gateway → tencentcloudapi.sms/ses |
| cron / Quartz | SCF timer / TKE CronJob | deployment-level; keep scheduler code, but multi-replica: add ShedLock/leader election or TKE CronJob, else replicas:1 (in-process scheduler fires on every replica — see container.md stateless) |

Per-language client-lib names and the COS SDK swap code are in `../../domains/<lang>.md`.

### Retarget rules (important)

- **No self-hosted fallback default.** Never keep a self-hosted host as a fallback (`getOrDefault("DB_HOST", "localhost")`) -- the migration gate fails on any literal self-hosted endpoint. Use a `<tencentdb-host>` placeholder or require the env var.
- **Inline-literal rule.** If endpoint/credentials are hardcoded inline in a source file (`new Jedis("localhost")`, `p.put("bootstrap.servers", "localhost:9092")`, `jdbc:...@127.0.0.1:1521`), edit THAT inline literal in place to the Tencent endpoint + auth and emit a `green` item on that source file. Do NOT mark it `blue`/"keep verbatim", and do NOT invent a new `application.yml`/`.env`/`kafka.properties` that doesn't exist in source -- the engine drops `build_changes` for non-existent files, so such a retarget silently never happens. `blue`/"keep verbatim" applies only to files with no inline self-hosted endpoint/credential literal.

## Grading

Blue = middleware whose client lib + behavior are unchanged (Kafka/Redis/ES → just re-point); Green = endpoint/credential/region retarget, COS SDK swap, Oracle/MySQL → TencentDB connection change; Red = self-hosted features with no managed equivalent, custom middleware behavior not supported by the managed service.

## Build & test

Build per language; connectivity tests to each managed service (CKafka, Redis, TencentDB, COS STS round-trip); behavior parity vs the self-hosted baseline.

## Red-flag items (manual)

| self-hosted feature with no managed equivalent | keep on self-hosted or redesign |
| custom middleware behavior unsupported by managed service | redesign or keep custom |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby) above it; never force-convert.
