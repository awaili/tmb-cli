# Domain guide — C++ (migrate onto Tencent Cloud)

> Injected into `{{DOMAIN_GUIDE}}`. Covers `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `onprem-to-tencent` / `lang-modernize`. C++ cloud usage is rarer and SDK coverage is narrower than Java/Python; some products must be flagged red.

## Target

C++ application: replace AWS C++ SDK (`aws-cpp-sdk-*`) / Alibaba C++ SDK calls with **Tencent Cloud C++ SDK** calls, retarget the database to **TencentDB**. Behavior preserved; only infrastructure calls and connection config change.

## Dependency switch (CMakeLists.txt → plan `build_changes`)

**Remove:** `aws-cpp-sdk-core`/`aws-cpp-sdk-s3`/...; Alibaba C++ SDK.

**Add:**
- **COS C++ SDK**: depends on Poco + OpenSSL; CMake build; `CosConfig`/`CosAPI` clients; static lib `libcossdk.a`, shared `libcossdk-shared.so/.dylib`.
- Common TC-API products: `tencentcloud-sdk-cpp` (namespace `tencentcloud`, per-product submodules like `tencentcloudapi::cvm`/`cdb`/`ckafka`/`scf`/`cmq`/`redis`/`ses`/`sms`/`vpc`/`cdn`/`clb`/`cam`/`sts`/`monitor`).
- DB: Oracle OCI → `libpqxx`/`libpq` (TDSQL PG); MySQL driver unchanged.

## Call mapping (AWS C++ SDK → Tencent Cloud)

| AWS C++ | Tencent Cloud | notes |
|---|---|---|
| `Aws::S3::S3Client` | `CosAPI` (COS C++ SDK) | `CosConfig(SecretId/SecretKey/Region)`; `PutObject/GetObject/ListObjects/DeleteObject` |
| DynamoDB | TcaplusDB / Redis | **red**: no official C++ TcaplusDB SDK; use HTTP API wrapper or call from another language |
| SQS/SNS | CMQ | `tencentcloudapi::cmq` (if a C++ SDK exists) else HTTP API |
| Kinesis | CKafka | `librdkafka` to CKafka |
| Lambda | SCF | **red**: C++ runtime and handler model differ; manual |
| SES/SMS | SES/SMS | `tencentcloudapi::ses/sms` or HTTP API |
| EC2/RDS/... | CVM/CDB/... | `tencentcloudapi::<product>` |

**Red:** when a Tencent Cloud product has no official C++ SDK, flag it red and recommend "HTTP API wrapper" or "move the call to a Java/Python layer" — never invent a non-existent SDK class.

## GCP source mappings (`gcp-sdk-to-tencent`)

**Dependency switch**: remove Google Cloud C++ SDK (`google-cloud-cpp` components, e.g. `google-cloud-cpp::storage`); add Tencent Cloud equivalents (COS C++ SDK + `tencentcloud-sdk-cpp`).

| GCP | Tencent Cloud | notes |
|---|---|---|
| Cloud Storage | COS C++ SDK (`CosAPI`) | `PutObject/GetObject/ListObjects/DeleteObject` |
| Pub/Sub | CMQ / CKafka | **red**: no official C++ SDK for CMQ; `librdkafka` to CKafka |
| Cloud Functions | SCF | **red**: C++ runtime/handler |
| Cloud SQL (MySQL/PG) | TencentDB for MySQL / TDSQL PG | `libpqxx`/MySQL connector unchanged, retarget |
| Firestore / Datastore | TcaplusDB / Redis | **red**: no C++ SDK; HTTP API or move to Java/Python |
| BigQuery / Spanner | Tencent Cloud Warehouse / TDSQL | **red**: separate migration |
| Memorystore (Redis) | TencentDB for Redis | Redis C client unchanged, retarget |
| Compute Engine / CLB / CDN / DNS / IAM | CVM / CLB / CDN / DNSPod / CAM | `tencentcloudapi::<product>` where a C++ SDK exists; else HTTP API |
| GKE | TKE | control-plane only (kubectl unchanged) |

## Azure source mappings (`azure-sdk-to-tencent`)

**Dependency switch**: remove Azure C++ SDK (`azure-identity-cpp`, `azure-storage-blobs-cpp`, etc.); add Tencent Cloud equivalents.

| Azure | Tencent Cloud | notes |
|---|---|---|
| Blob Storage | COS C++ SDK (`CosAPI`) | same COS usage |
| Queue Storage / Service Bus / Event Hubs | CMQ / CKafka | **red**: no official C++ SDK for CMQ; `librdkafka` to CKafka |
| Azure Functions | SCF | **red**: C++ runtime/handler |
| Azure SQL / Azure DB for MySQL/PG | TencentDB for SQL Server / TencentDB for MySQL / TDSQL PG | `libpqxx`/MySQL connector retarget |
| Cosmos DB | TcaplusDB / Redis | **red**: no C++ SDK; HTTP API or move to Java/Python |
| Redis Cache | TencentDB for Redis | Redis C client unchanged, retarget |
| Entra ID / AD | CAM | **red**: identity model + no C++ SDK |
| VM / Load Balancer / CDN / DNS / Monitor | CVM / CLB / CDN / DNSPod / Cloud Monitor | `tencentcloudapi::<product>` where a C++ SDK exists; else HTTP API |
| Key Vault | SSM | **red**: no C++ SDK; HTTP API or move to Java/Python |
| AKS | TKE | control-plane only (kubectl unchanged) |

Region mapping: GCP `us-central1`/`europe-west1` → Tencent `ap-guangzhou`/...; Azure `eastus`/`westeurope` → `ap-*`.

## Configuration and credentials

- Region: AWS `us-east-1` → Tencent `ap-guangzhou`/...
- Credentials: `SecretId`/`SecretKey`; COS via `CosConfig`; common SDK via `Credential`.

## Tencent Cloud SDK usage reference (target)

When the recipe requires an SDK swap (`aws-sdk-to-tencent` / `aliyun-sdk-to-tencent`, or COS / control-plane under `onprem-to-tencent`), emit real Tencent Cloud SDK code per these patterns; do not invent API shapes. For `onprem-to-tencent` data-plane retarget (Kafka/Redis/MySQL/ES), keep the existing client library and only change endpoints/credentials — do not swap to a Tencent SDK.

**COS C++ SDK** (Poco + OpenSSL; CMake build; headers `CosConfig.h` / `CosAPI.h`):
```cpp
#include "CosConfig.h"
#include "CosAPI.h"

qcloud_cos::CosConfig config(/* AppId, SecretId, SecretKey, Region "ap-guangzhou" */);
qcloud_cos::CosAPI cos(config);
qcloud_cos::PutObjectByFileReq req("bucket-1250000000", "key", "/local/path");
qcloud_cos::PutObjectByFileResp resp;
cos.PutObject(req, &resp);
```

**Common TC-API products** (`tencentcloud-sdk-cpp`, namespace `tencentcloud`): construct `Credential(secretId, secretKey)`, a `<Product>Client` with region + profile, call typed `Request`/`Response` methods. When a product has **no official C++ SDK**, do not invent one — flag it red and recommend an HTTP API wrapper or moving the call to a Java/Python layer.

## Database connection

- Oracle OCI/Pro*C → `libpqxx` to TDSQL PG; connection string `host= port= dbname= user= password=`.
- SQL statements convert per `domains/sql.md`.

## onprem-to-tencent (self-hosted → Tencent managed)

For `onprem-to-tencent`, the data-plane client library usually stays the same — only endpoint/credentials/region retarget to the Tencent managed service. Switch to a Tencent SDK only for control-plane.

| Self-hosted | Tencent managed | client lib | change |
|---|---|---|---|
| self-hosted MySQL/PG | TencentDB for MySQL / TDSQL PG | `libpqxx`/`libpq`/MySQL connector unchanged | connection params/region |
| self-hosted Kafka | CKafka | `librdkafka` unchanged | bootstrap endpoints + SASL |
| self-hosted Redis | TencentDB for Redis | Redis C client unchanged | host/port/creds |
| self-hosted Redis sentinel/cluster | TencentDB for Redis | Redis C client unchanged | drop sentinel/cluster discovery → single host:port |
| self-hosted RabbitMQ | TDMQ for RabbitMQ | `rabbitmq-c`/amqp-cpp unchanged | host/vhost/user/password |
| self-hosted MongoDB | TencentDB for MongoDB | `mongocxx` unchanged | connection string retarget |
| self-hosted ClickHouse | TencentCloud ClickHouse | clickhouse-cpp unchanged | host/port/creds |
| self-hosted object store | COS | switch to COS C++ SDK | SDK swap + bucket/region |
| MinIO / S3-compatible store | COS | switch minio-cpp → COS C++ SDK | SDK swap + bucket/region |
| NFS mount / local disk file store | COS / CFS | switch file IO → COS C++ SDK | SDK swap; small hot files keep local + note CFS |
| self-hosted SMS | SMS | switch → Tencent Cloud SMS C++ SDK | SDK swap |

Connection retarget goes in `build_changes` on files that EXIST in the source tree, or as a `green` item on the source file that holds the literal — never on an invented config file.
**Retargeting rule**: when replacing a self-hosted host, never keep it as a fallback default in code or config — the migration gate fails on any literal self-hosted endpoint. Use a placeholder (`<tencentdb-host>`) or require the env var.
**Inline-literal rule (important)**: if the endpoint/credentials are hardcoded inline in a source file (e.g. `kafka_broker="localhost:9092"`, `connection_string="host=127.0.0.1 port=5432"`, a broker URL passed to a client constructor), you MUST edit that inline literal in place to the Tencent managed-service endpoint + auth. Emit a `green` item on THAT source file with the inline edit — do NOT mark the file `blue`/"keep verbatim", and do NOT invent a new CMake config / env file that doesn't exist in source (the engine drops `build_changes` for non-existent files, so such a retarget silently never happens). `blue`/"keep verbatim" applies only to files with no inline self-hosted endpoint/credential literal.

## Embedded SQL scan locations (convert per `domains/sql.md`)

Scan and convert in the application scope (`obj_type: "embedded"`): `libpqxx`/`libpq` query strings, residual Pro*C embedded SQL. Under TDSQL PG Oracle-compatibility mode prefer keeping Oracle SQL verbatim (blue); under PostgreSQL mode apply `domains/sql.md` mappings. Red items are preserved with `// tmb-uncertain: <reason>`.

## Language modernization (`lang-modernize`, only when CHANGE_SPEC includes it)

C++03/11 → C++17/20: `new/delete`→`make_unique`/`make_shared`, C arrays→`std::array`/`std::vector`, `printf`→`std::format` (C++20) or `iostream`, macro constants→`constexpr`, `typedef`→`using`, `NULL`→`nullptr`, `std::auto_ptr`→`unique_ptr`, raw loops→range-for + `<algorithm>`, `enum`→`enum class`, `strcpy`→`std::string`, `gettimeofday`→`chrono`, `std::bind`→lambda. CMake: `set(CMAKE_CXX_STANDARD 20)`.

## Red-flag items

Products without an official C++ SDK, SCF C++ runtime, ABI/public-header stability affected, Oracle OCI-specific calls. On-prem: RabbitMQ plugins/management-API usage unsupported by TDMQ; MongoDB replica-set manual ops/oplog tooling; NFS POSIX lock/symlink semantics on COS/CFS; POSIX file IO that must stay synchronous on local disk.

## Verification

`cmake -S . -B build && cmake --build build`; `ctest --test-dir build`; self-heal follows the same rule (never revert to the old SDK to clear an error).