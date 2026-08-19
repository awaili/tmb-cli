# Domain guide — Go (migrate onto Tencent Cloud)

> Injected into `{{DOMAIN_GUIDE}}`. Covers `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `gcp-sdk-to-tencent` / `azure-sdk-to-tencent` / `onprem-to-tencent` / `lang-modernize`.

## Target

Go application: switch cloud-service calls from AWS/Alibaba/GCP/Azure Go SDKs to **Tencent Cloud SDKs**, retarget the database to **TencentDB**. Behavior preserved; only infrastructure calls and connection config change. The standard `database/sql` interface stays — only the underlying driver import + DSN change.

## Dependency switch (go.mod → plan `build_changes`)

**Remove:**
- AWS: `github.com/aws/aws-sdk-go` (v1), `github.com/aws/aws-sdk-go-v2/...`
- Alibaba: `github.com/aliyun/aliyun-oss-go-sdk`, `github.com/aliyun/aliyun-cloudapi-go`, `github.com/aliyun/aliyun-go-sdk-*`
- GCP: `cloud.google.com/go/storage`, `cloud.google.com/go/pubsub`, `cloud.google.com/go/compute`, `cloud.google.com/go/*`
- Azure: `github.com/Azure/azure-sdk-for-go/sdk/*` (e.g. `azblob`, `azidentity`), legacy `github.com/Azure/azure-sdk-for-go/...`, `github.com/Azure/azure-storage-blob-go/*`

**Add** (only products actually used):
- Common TC-API products: `github.com/tencentcloud/tencentcloud-sdk-go/tencentcloud/<product>/<version>` — e.g. `cvm/v20170312`/`cdb`/`ckafka`/`scf`/`cmq`/`redis`/`ses`/`sms`/`vpc`/`cdn`/`clb`/`cam`/`sts`/`monitor`. (Module root `github.com/tencentcloud/tencentcloud-sdk-go`.)
- **COS (object storage) is separate**: `github.com/tencentyun/cos-go-sdk-v5`, package `cos` (not part of tencentcloud-sdk-go).
- DB driver: Oracle `github.com/godror/godror` / `github.com/sijms/go-ora/v2` → TDSQL PG `github.com/jackc/pgx/v5/stdlib` (or `github.com/lib/pq`); MySQL → TencentDB for MySQL driver `github.com/go-sql-driver/mysql` unchanged. The `database/sql` call sites stay; only the `sql.Open(driverName, dsn)` driver name + DSN change.

## Cloud-service call mapping (AWS → Tencent Cloud)

| AWS | Tencent Cloud | SDK / notes |
|---|---|---|
| S3 (`s3.New(...)` / `s3manager`) | COS (`cos.NewClient`) | `github.com/tencentyun/cos-go-sdk-v5`; `Object.Put/Get/Delete/Bucket.Get`; bucket URL `https://<bucket>-<appid>.cos.<region>.myqcloud.com`; `SecretID`/`SecretKey` |
| DynamoDB | TcaplusDB / TencentDB for Redis | **red**: large data-model/API gap, needs manual review; simple KV → Redis |
| SQS | CMQ (queue) | `tencentcloud.cmq` |
| SNS | CMQ (topic) | `tencentcloud.cmq` |
| Kinesis | CKafka | Kafka protocol; connect `github.com/segmentio/kafka-go` or `github.com/IBM/sarama` to CKafka endpoints |
| Lambda | SCF | **red**: handler signature and trigger model differ; code-level rewrite |
| SES | Tencent SES | `tencentcloud.ses` |
| SMS (via SNS) | Tencent SMS | `tencentcloud.sms` |
| RDS/Aurora | TencentDB (CDB) | change DSN; SDK `DescribeDBInstances` etc. |
| CloudWatch | Cloud Monitor | `tencentcloud.monitor` |
| IAM / STS | CAM / STS | `tencentcloud.cam`, `tencentcloud.sts` (temp credentials) |
| EC2 | CVM | `tencentcloud.cvm` |
| ELB | CLB | `tencentcloud.clb` |
| VPC | VPC | `tencentcloud.vpc` |
| Route53 | DNSPod | `tencentcloud.dnspod` |
| CloudFront | CDN | `tencentcloud.cdn` |

Alibaba mapping is isomorphic: OSS→COS, MQ (RocketMQ)→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM, STS→STS.

## GCP source mappings (`gcp-sdk-to-tencent`)

**Dependency switch**: remove `cloud.google.com/go/*` packages (e.g. `/storage`, `/pubsub`, `/compute`, `/bigquery`, `/firestore`, `/secretmanager`); add Tencent Cloud equivalents as above (COS via `github.com/tencentyun/cos-go-sdk-v5`, others via `github.com/tencentcloud/tencentcloud-sdk-go/tencentcloud/<product>/<version>`).

| GCP | Tencent Cloud | notes |
|---|---|---|
| Cloud Storage (`storage.Client`) | COS (`cos.NewClient`) | same COS usage as the AWS path |
| Pub/Sub | CMQ (topic) / CKafka (streaming) | `tencentcloud.cmq` / kafka-go |
| Cloud Functions | SCF | **red**: handler/event rewrite |
| Cloud SQL (MySQL/PG) | TencentDB for MySQL / TDSQL PG | `database/sql` driver + DSN retarget |
| Firestore / Datastore | TcaplusDB / Redis | **red**: data-model gap |
| BigQuery | Tencent Cloud Warehouse (CDW/TCHouse) | **red**: separate migration |
| Spanner | TDSQL | **red**: data-model |
| Memorystore (Redis) | TencentDB for Redis | `github.com/redis/go-redis/v9` unchanged, retarget |
| IAM | CAM | `tencentcloud.cam` |
| Compute Engine | CVM | `tencentcloud.cvm` |
| Cloud Load Balancing | CLB | `tencentcloud.clb` |
| Cloud CDN | CDN | `tencentcloud.cdn` |
| Cloud DNS | DNSPod | `tencentcloud.dnspod` |
| Cloud Monitoring | Cloud Monitor | `tencentcloud.monitor` |
| Secret Manager | SSM (Secrets Manager) | `tencentcloud.ssm` |
| KMS | KMS | `tencentcloud.kms` |
| GKE | TKE | control-plane only |
| Cloud Run | SCF / Tencent Cloud Run | container workloads |

## Azure source mappings (`azure-sdk-to-tencent`)

**Dependency switch**: remove `github.com/Azure/azure-sdk-for-go/sdk/*` (e.g. `azblob`, `azidentity`, `azcore`) and legacy `github.com/Azure/azure-sdk-for-go/...`; add Tencent Cloud equivalents.

| Azure | Tencent Cloud | notes |
|---|---|---|
| Blob Storage (`azblob.Client`) | COS (`cos.NewClient`) | same COS usage |
| Queue Storage | CMQ (queue) | `tencentcloud.cmq` |
| Service Bus | CMQ (queue/topic) / CKafka | `tencentcloud.cmq` / kafka-go |
| Event Hubs | CKafka | kafka-go |
| Event Grid | CMQ / SCF triggers | |
| Azure Functions | SCF | **red**: handler rewrite |
| Azure SQL | TencentDB for SQL Server (same dialect) or TDSQL PG (with T-SQL→PL/pgSQL) | dialect decision |
| Azure DB for MySQL/PG | TencentDB for MySQL / TDSQL PG | connection retarget |
| Cosmos DB | TcaplusDB / Redis | **red**: data-model gap |
| Redis Cache | TencentDB for Redis | `github.com/redis/go-redis/v9` unchanged, retarget |
| Entra ID / AD | CAM | **red**: identity model differs |
| VM | CVM | `tencentcloud.cvm` |
| Load Balancer | CLB | `tencentcloud.clb` |
| CDN | CDN | `tencentcloud.cdn` |
| Azure DNS | DNSPod | `tencentcloud.dnspod` |
| Azure Monitor | Cloud Monitor | `tencentcloud.monitor` |
| Key Vault | SSM (Secrets Manager) | `tencentcloud.ssm` |
| AKS | TKE | control-plane only |

Region mapping: GCP `us-central1`/`europe-west1` → Tencent `ap-guangzhou`/...; Azure `eastus`/`westeurope` → `ap-*`.

## Configuration and credentials

- Region: `ap-guangzhou`/`ap-shanghai`/`ap-beijing`/`ap-nanjing`/`ap-chengdu`/`ap-hongkong`/... (replaces AWS `us-east-1` etc., Alibaba `cn-hangzhou` etc., GCP `us-central1`, Azure `eastus`).
- Credentials: AWS `os.Getenv("AWS_ACCESS_KEY_ID")`/`AWS_SECRET_ACCESS_KEY` → `TENCENTCLOUD_SECRET_ID`/`TENCENTCLOUD_SECRET_KEY`; Alibaba `ALIBABACLOUD_ACCESS_KEY_ID` → same. Profile/shared-config → Tencent Cloud Credential.

## Tencent Cloud SDK usage reference (target)

When the recipe requires an SDK swap (`aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `gcp-sdk-to-tencent` / `azure-sdk-to-tencent`, or COS / control-plane under `onprem-to-tencent`), emit real Tencent Cloud SDK code per these patterns; do not invent API shapes. For `onprem-to-tencent` data-plane retarget (Kafka/Redis/MySQL/ES), keep the existing client library and only change endpoints/credentials — do not swap to a Tencent SDK.

**COS** (`github.com/tencentyun/cos-go-sdk-v5`, package `cos`):
```go
import (
    "context"
    "net/http"
    "net/url"
    "os"
    "github.com/tencentyun/cos-go-sdk-v5"
)

u, _ := url.Parse("https://bucket-1250000000.cos.ap-guangzhou.myqcloud.com")
client := cos.NewClient(&cos.BaseURL{BucketURL: u}, &http.Client{
    Transport: &cos.AuthorizationTransport{
        SecretID:  os.Getenv("TENCENTCLOUD_SECRET_ID"),
        SecretKey: os.Getenv("TENCENTCLOUD_SECRET_KEY"),
    },
})
client.Object.Put(context.Background(), "key", cos.ObjectPutOptions{})
client.Object.Get(context.Background(), "key", nil)
client.Object.Delete(context.Background(), "key")
```
For app-side COS, fetch temp credentials via STS (`tencentcloud.sts`) and pass `SecretID`/`SecretKey`/`X-Cos-Security-Token` (set `Transport.SecretToken`).

**Common TC-API products** (`github.com/tencentcloud/tencentcloud-sdk-go/tencentcloud/<product>/<version>`):
```go
import (
    "github.com/tencentcloud/tencentcloud-sdk-go/tencentcloud/common"
    "github.com/tencentcloud/tencentcloud-sdk-go/tencentcloud/common/profile"
    "github.com/tencentcloud/tencentcloud-sdk-go/tencentcloud/cvm/v20170312"
)

cred := common.NewCredential(secretID, secretKey)
cpf := profile.NewClientProfile()
cpf.HttpProfile.Endpoint = "cvm.tencentcloudapi.com"
client, _ := cvm.NewClient(cred, "ap-guangzhou", cpf)
req := cvm.NewDescribeInstancesRequest()
resp, _ := client.DescribeInstances(req)
```
All common TC-API products follow this shape: `<product>.NewClient(cred, region, clientProfile)`, endpoint `<product>.tencentcloudapi.com`, typed `Request`/`Response` structs. Same pattern for `cdb`/`ckafka`/`scf`/`cmq`/`redis`/`ses`/`sms`/`vpc`/`clb`/`cam`/`sts`/`monitor`.

## Database connection (convert SQL alongside `domains/sql.md`)

- Oracle: `sql.Open("godror", "user/pwd@host:1521/sid")` / `sql.Open("oracle", "...")` → TDSQL PG `sql.Open("pgx", "host=<tdsql-pg-host> port=5432 dbname=db user=u password=p")` (or `"postgres"` driver via `github.com/lib/pq`).
- MySQL: `sql.Open("mysql", "user:pwd@tcp(host:3306)/db")` → TencentDB for MySQL, driver `github.com/go-sql-driver/mysql` unchanged; only the DSN host/creds/region change.
- The `database/sql` call sites (`db.Query`, `db.Exec`, `*sql.Stmt`, `*sql.Rows`) stay unchanged; only the `sql.Open` driver name + DSN change. GORM (`gorm.io/gorm` + driver `gorm.io/driver/postgres`/`mysql`) similarly only retargets the DSN.
- Oracle-specific SQL/functions in raw query strings convert per `domains/sql.md`; red items are flagged in sync.

## onprem-to-tencent (self-hosted → Tencent managed)

For `onprem-to-tencent`, the data-plane client library usually stays the same — only endpoint/credentials/region retarget to the Tencent managed service. Switch to a Tencent SDK only for control-plane (create/manage resources), which applications rarely do.

| Self-hosted | Tencent managed | client lib | change |
|---|---|---|---|
| self-hosted MySQL/PG | TencentDB for MySQL / TDSQL PG | `database/sql` + driver unchanged | DSN/creds/region |
| self-hosted Kafka | CKafka | `segmentio/kafka-go` / `sarama` unchanged | bootstrap endpoints + SASL |
| self-hosted Redis | TencentDB for Redis | `github.com/redis/go-redis/v9` unchanged | host/port/creds |
| self-hosted Redis sentinel/cluster | TencentDB for Redis | `go-redis` unchanged | drop sentinel/cluster discovery → single host:port |
| self-hosted ES | Tencent Cloud ES | `olivere/elastic` / `elastic/go-elasticsearch` unchanged | endpoint |
| self-hosted RabbitMQ | TDMQ for RabbitMQ | `rabbitmq/amqp091` unchanged | host/vhost/user/password |
| self-hosted MongoDB | TencentDB for MongoDB | `go.mongodb.org/mongo-driver` unchanged | connection string retarget |
| self-hosted Memcached | TencentDB for Redis | switch `bradfitz/gomemcache` → `go-redis` | cache API swap (set/get/delete) |
| self-hosted Solr | Tencent Cloud ES | switch Solr client → ES Go client | SDK swap + index mapping |
| self-hosted ClickHouse | TencentCloud ClickHouse | `ClickHouse/clickhouse-go` unchanged | host/port/creds |
| self-hosted object store | COS | switch to `github.com/tencentyun/cos-go-sdk-v5` | SDK swap + bucket/region |
| MinIO / S3-compatible store | COS | switch `minio-go` → `cos-go-sdk-v5` | SDK swap + bucket/region |
| NFS mount / local disk file store | COS / CFS | switch file IO → `cos-go-sdk-v5` | SDK swap; small hot files keep local + note CFS |
| ZooKeeper/Consul/Nacos registry | TSE / keep on TKE | `go-zookeeper`/`consul`/`nacos-sdk-go` unchanged | registry endpoint retarget |
| log pipeline (Filebeat/Logstash) | CLS | config-level | shipper output → CLS |
| Prometheus/Grafana | TMP + Grafana | config-level | remote write endpoint → TMP |
| self-hosted SMS / mail relay | SMS / SES | switch gateway client → `tencentcloud.sms/ses` | SDK swap |
| cron / robfig/cron scheduler | SCF timer / TKE CronJob | code unchanged | multi-replica: redsync leader election or TKE CronJob, else replicas:1 (see container.md stateless) |

Connection retarget goes in `build_changes` on files that EXIST in the source tree, or as a `green` item on the source file that holds the literal — never on an invented config file.
**Retargeting rule**: when replacing a self-hosted host, never keep it as a fallback default (`os.Getenv("DB_HOST", "localhost")` — note: Go's `os.Getenv` returns `""` on missing, so a literal `127.0.0.1` default in code must be removed) — the migration gate fails on any literal self-hosted endpoint. Use a placeholder (`<tencentdb-host>`) or require the env var (`os.Getenv("DB_HOST")` with no fallback).
**Inline-literal rule (important)**: if the endpoint/credentials are hardcoded inline in a source file (e.g. `sql.Open("mysql", "user:pwd@tcp(localhost:3306)/db")`, `kafka.NewReader(..., kafka.ReaderConfig{Brokers: []string{"localhost:9092"}})`, `redis.NewClient(&redis.Options{Addr: "localhost:6379"})`), you MUST edit that inline literal in place to the Tencent managed-service endpoint + auth (CKafka VPC endpoint + SASL; `<tencentdb-host>` DSN; Redis host:port). Emit a `green` item on THAT source file with the inline edit — do NOT mark the file `blue`/"keep verbatim", and do NOT invent a new `config.go`/`.env`/`kafka.properties` that doesn't exist in source (the engine drops `build_changes` for non-existent files, so such a retarget silently never happens). `blue`/"keep verbatim" applies only to files with no inline self-hosted endpoint/credential literal.

## Embedded SQL scan locations (convert per `domains/sql.md`)

Scan and convert these in the application scope (`obj_type: "embedded"`): raw `database/sql` query strings (`db.Query("...")`, `db.Exec("...")`, `*sql.Stmt`), GORM raw SQL (`db.Raw(...)`, `db.Exec(...)`), `sqlx` named queries, `query`/`exec` string constants. Under TDSQL PG Oracle-compatibility mode prefer keeping Oracle SQL verbatim (blue); under PostgreSQL mode apply `domains/sql.md` Section B mappings to each statement. Red items are preserved with `// tmb-uncertain: <reason>`.

## Language-version upgrade (`lang-modernize`, only when CHANGE_SPEC includes it)

Go version upgrade (e.g. go1.16 → go1.21/1.22, bump `go` directive in `go.mod`): `ioutil`→`io`+`os` (`ioutil.ReadFile`→`os.ReadFile`, `ioutil.WriteFile`→`os.WriteFile`, `ioutil.ReadAll`→`io.ReadAll`, `ioutil.TempFile`→`os.CreateTemp`, `ioutil.NopCloser`→`io.NopCloser`, `ioutil.Discard`→`io.Discard`) — deprecated in Go 1.16; `rand.Seed` removed in Go 1.20 (use `rand.New(rand.NewSource(...))` or `rand.Seed`→auto-seeded `math/rand/v2` in 1.22); `golang.org/x/net/context`→`context`; `interface{}`→`any` (1.18+); adopt generics (type parameters) where a pre-generics helper was hand-written; `errors.As`/`errors.Is` over manual type-assertion; `errors.Join` (1.20+); `slices`/`maps` stdlib packages (1.21+) over hand-rolled helpers; `log/slog` (1.21+) where appropriate. Preserve behavior; watch for `rand` seeding semantics changes.

## Red-flag items (manual)

SCF handler rewrite, DynamoDB/Cosmos DB→TcaplusDB data-model gap, IAM/Entra ID policy semantic differences, Oracle-specific SQL in raw query strings, AWS/Alibaba/GCP/Azure features with no Tencent Cloud equivalent, products with no Tencent Go SDK (fall back to a thin HTTP API wrapper or move to Java/Python). On-prem: RabbitMQ plugins/management-API usage unsupported by TDMQ; MongoDB replica-set manual ops/oplog tooling; NFS POSIX lock/symlink semantics on COS/CFS; custom Prometheus exporters; ZooKeeper leadership/ordering guarantees; POSIX file IO that must stay synchronous on local disk.

## Verification

- Build: `go build ./...`; vet `go vet ./...`; tests `go test ./...`.
- Self-heal: feed compile errors back; **never revert to the old SDK** to clear an error — find the correct Tencent Cloud SDK usage instead. The `database/sql` interface is stable; driver/DSN errors are fixed by correcting the import + DSN, never by reintroducing the old driver.