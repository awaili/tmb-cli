# Domain guide — Python (migrate onto Tencent Cloud)

> Injected into `{{DOMAIN_GUIDE}}`. Covers `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `onprem-to-tencent` / `lang-modernize`.

## Target

Python application: replace `boto3`/Alibaba SDK calls with **Tencent Cloud SDK** calls, retarget the database to **TencentDB**. Behavior preserved; only infrastructure calls and connection config change.

## Dependency switch (requirements.txt / pyproject.toml → plan `build_changes`)

**Remove:** `boto3`/`botocore`, `aliyun-python-sdk-*`/`aliyun-python-sdk-core`, `oss2`.

**Add:**
- Common TC-API products: `tencentcloud-sdk-python-<product>` — e.g. `-cvm`/`-cdb`/`-ckafka`/`-scf`/`-cmq`/`-redis`/`-ses`/`-sms`/`-vpc`/`-cdn`/`-clb`/`-cam`/`-sts`/`-monitor`. Import `tencentcloud.<product>.<version>_client`.
- **COS is separate**: `cos-python-sdk-v5`, import `from qcloud_cos import CosConfig, CosS3Client`.
- DB: `oracledb`/`cx_Oracle` → `psycopg2`/`psycopg[binary]` (TDSQL PG); MySQL driver unchanged.

## Call mapping (boto3 → Tencent Cloud)

| boto3 | Tencent Cloud | notes |
|---|---|---|
| `boto3.client('s3')` | `CosS3Client(CosConfig(...))` | `put_object/get_object/list_objects/delete_object`; region `ap-xxx`; SecretId/SecretKey |
| `boto3.client('sqs'/'sns')` | CMQ | `tencentcloud.cmq.*_client` |
| `boto3.client('dynamodb')` | TcaplusDB / Redis | **red**: data-model gap; manual review |
| `boto3.client('kinesis')` | CKafka | `kafka-python` to CKafka |
| `boto3.client('lambda')` | SCF | **red**: handler/event model differs |
| `boto3.client('ses')` | SES | `tencentcloud.ses` |
| `boto3.client('sns' publish SMS)` | SMS | `tencentcloud.sms` |
| `boto3.client('rds')` | TencentDB | `tencentcloud.cdb` |
| `boto3.client('cloudwatch')` | Cloud Monitor | `tencentcloud.monitor` |
| `boto3.client('iam'/'sts')` | CAM / STS | `tencentcloud.cam` / `tencentcloud.sts` |
| `boto3.client('ec2')` | CVM | `tencentcloud.cvm` |

Alibaba: `oss2`→COS, Alibaba MQ→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM.

## GCP source mappings (`gcp-sdk-to-tencent`)

**Dependency switch**: remove `google-cloud-*` packages (e.g. `google-cloud-storage`, `google-cloud-pubsub`, `google-cloud-compute`, `google-cloud-bigquery`, `google-cloud-firestore`); add Tencent Cloud equivalents as above (`cos-python-sdk-v5` + `tencentcloud-sdk-python-<product>`).

| GCP | Tencent Cloud | notes |
|---|---|---|
| Cloud Storage (`from google.cloud import storage`) | COS (`CosS3Client`) | same COS usage as the AWS path |
| Pub/Sub | CMQ (topic) / CKafka (streaming) | `tencentcloud.cmq` / `kafka-python` |
| Cloud Functions | SCF | **red**: handler/event rewrite |
| Cloud SQL (MySQL/PG) | TencentDB for MySQL / TDSQL PG | connection params retarget |
| Firestore / Datastore | TcaplusDB / Redis | **red**: data-model gap |
| BigQuery | Tencent Cloud Warehouse (CDW/TCHouse) | **red**: separate migration |
| Memorystore (Redis) | TencentDB for Redis | `redis-py` unchanged, retarget |
| IAM | CAM | `tencentcloud.cam` |
| Compute Engine | CVM | `tencentcloud.cvm` |
| Cloud Load Balancing | CLB | `tencentcloud.clb` |
| Cloud CDN | CDN | `tencentcloud.cdn` |
| Cloud DNS | DNSPod | `tencentcloud.dnspod` |
| Cloud Monitoring | Cloud Monitor | `tencentcloud.monitor` |
| Secret Manager | SSM (Secrets Manager) | `tencentcloud.ssm` |
| GKE | TKE | control-plane only |

## Azure source mappings (`azure-sdk-to-tencent`)

**Dependency switch**: remove `azure-*` and `azure-mgmt-*` packages (e.g. `azure-storage-blob`, `azure-identity`, `azure-mgmt-compute`); add Tencent Cloud equivalents.

| Azure | Tencent Cloud | notes |
|---|---|---|
| Blob Storage (`from azure.storage.blob import BlobServiceClient`) | COS (`CosS3Client`) | same COS usage |
| Queue Storage | CMQ (queue) | `tencentcloud.cmq` |
| Service Bus | CMQ (queue/topic) / CKafka | `tencentcloud.cmq` / `kafka-python` |
| Event Hubs | CKafka | `kafka-python` |
| Event Grid | CMQ / SCF triggers | |
| Azure Functions | SCF | **red**: handler rewrite |
| Azure SQL | TencentDB for SQL Server (same dialect) or TDSQL PG (with T-SQL→PL/pgSQL) | dialect decision |
| Azure DB for MySQL/PG | TencentDB for MySQL / TDSQL PG | connection retarget |
| Cosmos DB | TcaplusDB / Redis | **red**: data-model gap |
| Redis Cache | TencentDB for Redis | `redis-py` unchanged, retarget |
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

- Region: AWS `us-east-1` / Alibaba `cn-hangzhou` → Tencent `ap-guangzhou`/`ap-shanghai`/...
- Credentials: env vars `TENCENTCLOUD_SECRET_ID`/`TENCENTCLOUD_SECRET_KEY`; profile → Tencent Cloud Credential.

## Tencent Cloud SDK usage reference (target)

When the recipe requires an SDK swap (`aws-sdk-to-tencent` / `aliyun-sdk-to-tencent`, or COS / control-plane under `onprem-to-tencent`), emit real Tencent Cloud SDK code per these patterns; do not invent API shapes. For `onprem-to-tencent` data-plane retarget (Kafka/Redis/MySQL/ES), keep the existing client library and only change endpoints/credentials — do not swap to a Tencent SDK.

**COS** (`cos-python-sdk-v5`, `from qcloud_cos import ...`):
```python
from qcloud_cos import CosConfig, CosS3Client

config = CosConfig(Region="ap-guangzhou", SecretId=secret_id, SecretKey=secret_key)
client = CosS3Client(config)
client.put_object(Bucket="bucket-1250000000", Key="key", Body=data)
client.get_object(Bucket="bucket-1250000000", Key="key")
client.delete_object(Bucket="bucket-1250000000", Key="key")
```
For app-side COS, fetch temp credentials via STS (`tencentcloud.sts`) and pass `SecretToken=` to `CosConfig`.

**Common TC-API products** (`tencentcloud-sdk-python-<product>`):
```python
from tencentcloud.common import credential
from tencentcloud.common.profile.client_profile import ClientProfile
from tencentcloud.common.profile.http_profile import HttpProfile
from tencentcloud.cvm.v20170312 import cvm_client, models

cred = credential.Credential(secret_id, secret_key)
http = HttpProfile(endpoint="cvm.tencentcloudapi.com")
client = cvm_client.CvmClient(cred, "ap-guangzhou", ClientProfile(httpProfile=http))
resp = client.DescribeInstances(models.DescribeInstancesRequest())
```
All common TC-API products follow this shape: `<product>_client.<Product>Client(cred, region, ClientProfile(httpProfile=...))`, endpoint `<product>.tencentcloudapi.com`, typed `Request`/`Response` models. Same pattern for `cdb`/`ckafka`/`scf`/`cmq`/`redis`/`ses`/`sms`/`vpc`/`clb`/`cam`/`sts`/`monitor`.

## Database connection

- Oracle `oracledb.connect(user/pwd, dsn=...)` → `psycopg2.connect(host=, port=, dbname=, user=, password=)` (TDSQL PG).
- SQL statements convert per `domains/sql.md`.

## onprem-to-tencent (self-hosted → Tencent managed)

For `onprem-to-tencent`, the data-plane client library usually stays the same — only endpoint/credentials/region retarget to the Tencent managed service. Switch to a Tencent SDK only for control-plane.

| Self-hosted | Tencent managed | client lib | change |
|---|---|---|---|
| self-hosted MySQL/PG | TencentDB for MySQL / TDSQL PG | `mysql-connector`/`psycopg` unchanged | connection params/region |
| self-hosted Kafka | CKafka | `kafka-python` unchanged | bootstrap endpoints + SASL |
| self-hosted Redis | TencentDB for Redis | `redis-py` unchanged | host/port/creds |
| self-hosted Redis sentinel/cluster | TencentDB for Redis | `redis-py` unchanged | drop sentinel/cluster discovery → single host:port |
| self-hosted ES | Tencent Cloud ES | `elasticsearch-py` unchanged | endpoint |
| self-hosted RabbitMQ | TDMQ for RabbitMQ | `pika` unchanged | host/vhost/user/password |
| self-hosted MongoDB | TencentDB for MongoDB | `pymongo` unchanged | connection string retarget |
| self-hosted Memcached | TencentDB for Redis | switch pymemcache/python-memcached → `redis-py` | cache API swap (set/get/delete) |
| Celery broker/result backend | TencentDB for Redis / TDMQ RabbitMQ | `celery` unchanged | `BROKER_URL`/`CELERY_RESULT_BACKEND` retarget |
| self-hosted Solr | Tencent Cloud ES | switch solrpy → `elasticsearch-py` | SDK swap + index mapping |
| self-hosted ClickHouse | TencentCloud ClickHouse | `clickhouse-driver` unchanged | host/port/creds |
| self-hosted object store | COS | switch to `cos-python-sdk-v5` | SDK swap + bucket/region |
| MinIO / S3-compatible store | COS | switch minio-py → `cos-python-sdk-v5` | SDK swap + bucket/region |
| NFS mount / local disk file store | COS / CFS | switch file IO → `cos-python-sdk-v5` | SDK swap; small hot files keep local + note CFS |
| ZooKeeper/Consul/Nacos registry | TSE / keep on TKE | kazoo/consul/nacos clients unchanged | registry endpoint retarget |
| log pipeline (Filebeat/Logstash) | CLS | config-level | shipper output → CLS |
| Prometheus/Grafana | TMP + Grafana | config-level | remote write endpoint → TMP |
| self-hosted SMS / mail relay | SMS / SES | switch → `tencentcloud-sdk-python` sms/ses | SDK swap |
| cron / Celery beat / APScheduler | SCF timer / TKE CronJob | code unchanged | multi-replica: redis.lock around job or TKE CronJob, else replicas:1 (see container.md stateless) |

Connection retarget goes in `build_changes` on files that EXIST in the source tree, or as a `green` item on the source file that holds the literal — never on an invented config file.
**Retargeting rule**: when replacing a self-hosted host, never keep it as a fallback default (`os.getenv("DB_HOST", "127.0.0.1")`) — the migration gate fails on any literal self-hosted endpoint. Use a placeholder (`<tencentdb-host>`) or require the env var (`os.environ["DB_HOST"]`).
**Inline-literal rule (important)**: if the endpoint/credentials are hardcoded inline in a source file (e.g. `KafkaConsumer(..., bootstrap_servers="localhost:9092")`, `pymongo.MongoClient("mongodb://localhost:27017")`, `redis.Redis(host="127.0.0.1")`), you MUST edit that inline literal in place to the Tencent managed-service endpoint + auth. Emit a `green` item on THAT source file with the inline edit — do NOT mark the file `blue`/"keep verbatim", and do NOT invent a new `settings.py`/`.env` that doesn't exist in source (the engine drops `build_changes` for non-existent files, so such a retarget silently never happens). `blue`/"keep verbatim" applies only to files with no inline self-hosted endpoint/credential literal.

## Embedded SQL scan locations (convert per `domains/sql.md`)

Scan and convert in the application scope (`obj_type: "embedded"`): `cursor.execute("...")` strings, SQLAlchemy `text()` / raw `select()`, pandas `read_sql` queries. Under TDSQL PG Oracle-compatibility mode prefer keeping Oracle SQL verbatim (blue); under PostgreSQL mode apply `domains/sql.md` mappings. Red items are preserved with `# tmb-uncertain: <reason>`.

## Language modernization (`lang-modernize`, only when CHANGE_SPEC includes it)

Py2→Py3 (`print` statement→function, `except E, e`→`except E as e`, `iteritems/has_key`→`items/in`, `unicode`/`basestring`→`str`, `urllib2`→`urllib.request`, `xrange`→`range`, `raise E, msg`→`raise E(msg)`, drop `six`/`__future__`); modern idioms (f-strings, `pathlib`, `dataclasses`, type hints, `asyncio.run`, PEP 604 `X | None`).

## Red-flag items

SCF handler rewrite, DynamoDB→TcaplusDB, features with no equivalent, Py2/Py3 semantic points needing manual verification. On-prem: RabbitMQ plugins/management-API usage unsupported by TDMQ; MongoDB replica-set manual ops/oplog tooling; NFS POSIX lock/symlink semantics on COS/CFS; custom Prometheus exporters; Celery on_success hooks / custom serializers not supported by the managed broker.

## Verification

`python -m compileall -q` / `pytest` / `ruff check` / `mypy`; self-heal follows the same rule (never revert to the old SDK to clear an error).