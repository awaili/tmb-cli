# Domain guide — Ruby (migrate onto Tencent Cloud)

> Injected into `{{DOMAIN_GUIDE}}`. Covers `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `gcp-sdk-to-tencent` / `azure-sdk-to-tencent` / `onprem-to-tencent` / `lang-modernize`.

## Target

Ruby application: switch cloud-service calls from AWS/Alibaba/GCP/Azure Ruby SDKs to **Tencent Cloud SDKs**, retarget the database to **TencentDB**. Behavior preserved; only infrastructure calls and connection config change.

> **COS caveat (important).** Tencent Cloud publishes an official Ruby SDK for the API-3.0 control plane (`tencentcloud-sdk-ruby`) but **there is NO official COS (object storage) Ruby SDK**. The COS XML API must be called via a hand-written HTTP client (`net/http`/`faraday`) with TC3-HMAC-SHA256 request signing, or via a community gem (`tencent_cos` targets v5 XML but is low-adoption/unmaintained) used with caution. Treat S3/OSS/Blob→COS in Ruby as a **red item** unless a thin signed-HTTP wrapper is acceptable — preserve with `# tmb-uncertain: no official COS Ruby SDK; HTTP-API wrapper needed`.

## Dependency switch (Gemfile → plan `build_changes`)

**Remove:**
- AWS: `aws-sdk-s3`, `aws-sdk-core`, `aws-sdk-*` (gem `Aws::S3::Client`)
- Alibaba: `aliyun-oss`, `aliyunsdkcore` (`Aliyun::OSS::Client`)
- GCP: `google-cloud-storage`, `google-cloud-pubsub`, `google-cloud-*` (`Google::Cloud::Storage`)
- Azure: `azure-storage-blob`, `azure-*` (`Azure::Storage::Blob::BlobService`) — Azure Ruby SDK is largely deprecated; expect red-flag handling.

**Add** (only products actually used):
- Common TC-API products: gem per product `tencentcloud-sdk-<product>` (e.g. `tencentcloud-sdk-cvm`/`-cdb`/`-ckafka`/`-scf`/`-cmq`/`-redis`/`-ses`/`-sms`/`-vpc`/`-cdn`/`-clb`/`-cam`/`-sts`/`-monitor`), plus the common gem `tencentcloud-sdk-common`. Ruby 2.3+. Namespace `TencentCloud::<Product>::V<date>` + `TencentCloud::Common`. **COS is NOT in this SDK family.**
- COS: no official gem — HTTP/XML API wrapper (red) or community `tencent_cos` (review first).
- DB driver: Oracle `ruby-oci8` (`OCI8.new`) → TDSQL PG `pg` (`PG.connect`); MySQL `mysql2` → TencentDB for MySQL unchanged. ActiveRecord: `activerecord-oracle_enhanced-adapter` → `activerecord-postgresql-adapter`; the model call sites stay, only the adapter/connection retargets.

## Cloud-service call mapping (AWS → Tencent Cloud)

| AWS | Tencent Cloud | SDK / notes |
|---|---|---|
| S3 (`Aws::S3::Client`) | COS | **red**: no official COS Ruby SDK — signed HTTP/XML wrapper or community gem; `put_object/get_object/delete_object` via COS XML API; bucket `BucketName-APPID`; region `ap-xxx` |
| DynamoDB | TcaplusDB / TencentDB for Redis | **red**: data-model/API gap; simple KV → Redis |
| SQS / SNS | CMQ | `tencentcloud-sdk-cmq` |
| Kinesis | CKafka | Kafka protocol; `ruby-kafka`/`rdkafka` to CKafka endpoints |
| Lambda | SCF | **red**: handler/event model differs |
| SES | Tencent SES | `tencentcloud-sdk-ses` |
| SMS (via SNS) | Tencent SMS | `tencentcloud-sdk-sms` |
| RDS/Aurora | TencentDB (CDB) | change connection; `tencentcloud-sdk-cdb` |
| CloudWatch | Cloud Monitor | `tencentcloud-sdk-monitor` |
| IAM / STS | CAM / STS | `tencentcloud-sdk-cam` / `-sts` |
| EC2 | CVM | `tencentcloud-sdk-cvm` |
| ELB / Route53 / CloudFront | CLB / DNSPod / CDN | clb/dnspod/cdn |

Alibaba mapping is isomorphic: OSS→COS (red — no COS Ruby SDK), MQ (RocketMQ)→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM, STS→STS.

## GCP source mappings (`gcp-sdk-to-tencent`)

**Dependency switch**: remove `google-cloud-*` gems (e.g. `google-cloud-storage`, `google-cloud-pubsub`); add Tencent Cloud equivalents as above.

| GCP | Tencent Cloud | notes |
|---|---|---|
| Cloud Storage (`Google::Cloud::Storage`) | COS | **red**: no official COS Ruby SDK |
| Pub/Sub | CMQ (topic) / CKafka (streaming) | cmq / rdkafka |
| Cloud Functions | SCF | **red**: handler/event rewrite |
| Cloud SQL (MySQL/PG) | TencentDB for MySQL / TDSQL PG | connection/dialect retarget |
| Firestore / Datastore | TcaplusDB / Redis | **red**: data-model gap |
| BigQuery | CDW/TCHouse | **red**: separate migration |
| Memorystore (Redis) | TencentDB for Redis | `redis` gem unchanged, retarget |
| IAM / Compute / LB / CDN / DNS | CAM / CVM / CLB / CDN / DNSPod | cam/cvm/clb/cdn/dnspod |
| Secret Manager | SSM | ssm |

## Azure source mappings (`azure-sdk-to-tencent`)

**Dependency switch**: remove `azure-storage-blob` (`BlobService`) and `azure-*` (mostly deprecated); add Tencent Cloud equivalents.

| Azure | Tencent Cloud | notes |
|---|---|---|
| Blob Storage (`BlobService`) | COS | **red**: no official COS Ruby SDK |
| Queue Storage / Service Bus | CMQ (queue/topic) / CKafka | cmq / rdkafka |
| Event Hubs | CKafka | rdkafka |
| Azure Functions | SCF | **red**: handler rewrite |
| Azure SQL | TencentDB for SQL Server (same dialect) or TDSQL PG (T-SQL→PL/pgSQL) | dialect decision |
| Azure DB for MySQL/PG | TencentDB for MySQL / TDSQL PG | connection retarget |
| Cosmos DB | TcaplusDB / Redis | **red**: data-model gap |
| Entra ID / AD | CAM | **red**: identity model differs (and Azure Ruby SDK deprecated) |
| VM / Load Balancer / CDN / DNS | CVM / CLB / CDN / DNSPod | cvm/clb/cdn/dnspod |
| Key Vault | SSM | ssm |

Region mapping: GCP `us-central1`/`europe-west1` → Tencent `ap-guangzhou`/...; Azure `eastus`/`westeurope` → `ap-*`.

## Configuration and credentials

- Region: `ap-guangzhou`/`ap-shanghai`/`ap-beijing`/... (replaces AWS `us-east-1`, Alibaba `cn-hangzhou`, GCP `us-central1`, Azure `eastus`).
- Credentials: env vars `TENCENTCLOUD_SECRET_ID`/`TENCENTCLOUD_SECRET_KEY` read via `ENV['TENCENTCLOUD_SECRET_ID']` (replaces AWS `Aws.config`/`~/.aws/credentials`, GCP `GOOGLE_APPLICATION_CREDENTIALS`, Azure `AZURE_*`).

## Tencent Cloud SDK usage reference (target)

When the recipe requires an SDK swap, emit real Tencent Cloud SDK code per these patterns; do not invent API shapes. For `onprem-to-tencent` data-plane retarget (Kafka/Redis/MySQL/ES), keep the existing client library and only change endpoints/credentials — do not swap to a Tencent SDK.

**COS** — no official Ruby SDK. Use the COS XML REST API with TC3-HMAC-SHA256 signing (red item by default):
```ruby
# COS has no official Ruby SDK. Sign a COS XML request with TC3-HMAC-SHA256 and call via net/http/faraday.
# PUT https://<bucket-name-1250000000>.cos.<region>.myqcloud.com/<key>
# Header: Authorization: COS3-HMAC-SHA256 ... ; x-cos-security-token (temp creds)
# This is a RED item — preserve with `# tmb-uncertain: no official COS Ruby SDK; signed-HTTP wrapper needed`.
```
Prefer temp credentials from STS (`tencentcloud-sdk-sts`). If a thin signed-HTTP wrapper is acceptable, emit it; otherwise stub and mark `tmb-uncertain`.

**Common TC-API products** (`tencentcloud-sdk-common` + `tencentcloud-sdk-<product>`):
```ruby
require 'tencentcloud-sdk-common'
require 'tencentcloud-sdk-cvm'

include TencentCloud::Common
include TencentCloud::Cvm::V20170312

begin
  cred = Credential.new(ENV['TENCENTCLOUD_SECRET_ID'], ENV['TENCENTCLOUD_SECRET_KEY'])
  http_profile = HttpProfile.new
  http_profile.endpoint = 'cvm.tencentcloudapi.com'
  client_profile = ClientProfile.new
  client_profile.sign_method = 'TC3-HMAC-SHA256'
  client_profile.http_profile = http_profile

  client = Client.new(cred, 'ap-guangzhou', client_profile)
  resp = client.DescribeInstances(DescribeInstancesRequest.new)
  puts resp.serialize
rescue TencentCloudSDKException => e
  warn e.message
end
```
All products follow this shape: `Client.new(cred, region, profile=nil)` (the class is `TencentCloud::<Product>::V<date>::Client`), endpoint `<product>.tencentcloudapi.com`, typed request/response models (`resp.serialize` or attribute access), `TencentCloudSDKException` on error. Same for `cdb`/`ckafka`/`scf`/`cmq`/`redis`/`ses`/`sms`/`vpc`/`clb`/`cam`/`sts`/`monitor`. OIDC/TKE role credentials via `TencentCloud::Common::OIDCCredential.new`.

## Database connection (convert SQL alongside `domains/sql.md`)

- Oracle: `OCI8.new(user, pass, host:1521/sid)` / `cursor.exec` → TDSQL PG `PG.connect(host: '<tdsql-pg-host>', port: 5432, dbname: 'db', user: 'u', password: 'p')` (`pg` gem). The query/prepare call sites move from `OCI8`/`cursor` to `PG::Connection#exec`/`exec_params`.
- MySQL: `Mysql2::Client.new(host:, username:, password:, database:)` → TencentDB for MySQL, `mysql2` unchanged; only host/creds change.
- ActiveRecord: `activerecord-oracle_enhanced-adapter` → `activerecord-postgresql-adapter`; `database.yml` adapter `oracle_enhanced`→`postgresql` + host/creds retarget. Model/relation call sites stay; `find_by_sql`/`execute` raw Oracle SQL converts per `domains/sql.md`.

## onprem-to-tencent (self-hosted → Tencent managed)

For `onprem-to-tencent`, the data-plane client library usually stays the same — only endpoint/credentials/region retarget. Swap to a Tencent SDK only for COS (red — see caveat) and control-plane.

| Self-hosted | Tencent managed | client lib | change |
|---|---|---|---|
| self-hosted MySQL/PG | TencentDB for MySQL / TDSQL PG | `mysql2`/`pg` unchanged | connection params/region |
| self-hosted Kafka | CKafka | `ruby-kafka` / `rdkafka` unchanged | bootstrap + SASL |
| self-hosted Redis | TencentDB for Redis | `redis` gem unchanged | host/port/creds |
| self-hosted ES | Tencent Cloud ES | `elasticsearch` gem unchanged | endpoint |
| self-hosted RabbitMQ | TDMQ for RabbitMQ | `bunny` unchanged | host/vhost/user/password |
| self-hosted MongoDB | TencentDB for MongoDB | `mongo` gem unchanged | connection string retarget |
| self-hosted object store | COS | **red**: no official COS Ruby SDK — HTTP wrapper | bucket/region |
| MinIO / S3-compatible store | COS | switch `minio` gem → COS HTTP wrapper (red) | bucket/region |
| self-hosted Memcached | TencentDB for Redis | switch `dalli` → `redis` gem | cache API swap |
| Sidekiq (Redis) / whenever cron | TencentDB for Redis / SCF timer | Sidekiq unchanged | Redis connection retarget |

Connection retarget goes in `build_changes` on files that EXIST in the source tree, or as a `green` item on the source file that holds the literal — never on an invented config file.
**Retargeting rule**: never keep a self-hosted host as a fallback default (`host = ENV.fetch('DB_HOST', '127.0.0.1')`) — the gate fails on any literal self-hosted endpoint. Use a placeholder (`<tencentdb-host>`) or require the env var (`ENV.fetch('DB_HOST')` with no fallback).
**Inline-literal rule**: if endpoints/credentials are hardcoded inline (e.g. `PG.connect(host: '127.0.0.1', ...)`, `Redis.new(host: '127.0.0.1', port: 6379)`, `Kafka.new(seed_brokers: ['localhost:9092'])`), edit that inline literal in place to the Tencent managed-service endpoint + auth; emit a `green` item on THAT file. Do NOT mark it `blue`/"keep verbatim" and do NOT invent a new `config.rb`/`.env` that doesn't exist in source.

## Embedded SQL scan locations (convert per `domains/sql.md`)

Scan and convert in the application scope (`obj_type: "embedded"`): ActiveRecord `find_by_sql(...)`/`connection.execute(...)`/`exec_query(...)`, `PG::Connection#exec`/`exec_params`, `Mysql2::Client#query` raw strings, Sequel `DB.fetch(...)`. Under TDSQL PG Oracle-compatibility mode keep Oracle SQL verbatim (blue); under PostgreSQL mode apply `domains/sql.md` mappings. Red items are preserved with `# tmb-uncertain: <reason>`.

## Language-version upgrade (`lang-modernize`, only when CHANGE_SPEC includes it)

Ruby 2 → 3 (bump `Gemfile`/`.ruby-version`): Ruby 3 keyword-argument separation (positional hash must be explicit `**`/`Hash`); frozen-string-literals (`# frozen_string_literals: true`); `Net::HTTP` modern usage; `Enumerable#filter_map`, endless/infinite ranges, pattern matching (`in`/`case/in`), `Hash#transform_keys`, rightward assignment (`=>`); adopt Sorbet/RBS type signatures where present; replace deprecated `Fixnum`/`Bignum` (unified `Integer` since 2.4), `sprintf`→`String#%`/format idioms. Watch for keyword-arg breakage (the main Ruby 3 migration pain) and removed stdlib gems (e.g. `net-smtp`/`net-ftp` extracted in 3.0 — add to Gemfile).

## Red-flag items (manual)

**No official COS Ruby SDK** (signed HTTP wrapper or community gem — review), SCF handler/trigger rewrite, DynamoDB/Cosmos DB→TcaplusDB data-model gap, Entra ID/AD→CAM identity-model differences (Azure Ruby SDK deprecated), Oracle-specific SQL in raw query strings, `OCI8`→`pg` is a call-site rewrite (green but review), Ruby 3 keyword-arg breakage, features with no Tencent Ruby SDK product (fall back to a thin HTTP API wrapper). On-prem: RabbitMQ plugins/management-API unsupported by TDMQ; NFS POSIX semantics on COS/CFS; custom Prometheus exporters.

## Verification

- Build: `ruby -c` (syntax each file); tests `bundle exec rake test` / `rspec`; lint `rubocop`; types `srb tc` (Sorbet) where configured.
- Self-heal: feed errors back; **never revert to the old SDK** to clear an error — find the correct Tencent Cloud SDK usage (or the documented COS signed-HTTP approach) instead.