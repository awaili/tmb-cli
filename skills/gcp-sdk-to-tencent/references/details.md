# gcp-sdk-to-tencent -- target specifics

Migrate application code (Java/Python/C++/Go/JS/C#/PHP/Ruby) from Google Cloud SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. Cloud Storage→COS, Pub/Sub→CMQ/CKafka, Cloud Functions→SCF, Cloud SQL→TencentDB, Firestore→TcaplusDB, BigQuery→CDW, IAM→CAM, Compute Engine→CVM, Cloud Load Balancing→CLB, Cloud CDN→CDN, Cloud DNS→DNSPod.

## Target

Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK / `github.com/tencentyun/cos-go-sdk-v5` / `cos-nodejs-sdk-v5` / `Tencent.QCloud.Cos.Sdk` / `qcloud/cos-sdk-v5`; others via `tencentcloud-sdk-{java,python,cpp,go,javascript,csharp,php,ruby}`) + TencentDB (Cloud SQL MySQL/PG → TencentDB for MySQL / TDSQL PG via `org.postgresql`/psycopg/libpqxx). Region `us-central1`/... → `ap-*`; credentials `SecretId`/`SecretKey` (env `TENCENTCLOUD_SECRET_ID/KEY`).

## Grading

### Blue (keep verbatim / connection-only)
- Cloud SQL MySQL/PG → TencentDB for MySQL / TDSQL PG — connection change only.

### Green (auto-convert)
- Cloud Storage → COS
- Pub/Sub → CMQ / CKafka
- Cloud SQL → TencentDB
- IAM → CAM
- Compute Engine → CVM; Cloud LB → CLB
- Cloud CDN → CDN; Cloud DNS → DNSPod
- Cloud Monitoring → Monitor; Secret Manager → SSM
- Memorystore → TencentDB for Redis

### Red (manual — preserve + `tmb-uncertain`)
- Cloud Functions → SCF — handler/trigger rewrite
- Firestore / Datastore → TcaplusDB — data-model gap (simple KV → Redis)
- BigQuery → CDW/TCHouse — separate data-warehouse migration
- Spanner → TDSQL — data-model redesign
- no Tencent equivalent — keep behind flag
- no C++ SDK for a product — HTTP API wrapper or move to Java/Python

## Build & test

Build per language; COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.

## Red-flag items (manual)

| Cloud Functions → SCF | handler/trigger rewrite |
| Firestore/Datastore → TcaplusDB | data-model gap; manual review (simple KV → Redis) |
| BigQuery → CDW/TCHouse | separate data-warehouse migration |
| Spanner → TDSQL | data-model redesign |
| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby) above it; never force-convert.
