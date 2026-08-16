# gcp-sdk-to-tencent -- target specifics

Migrate application code (Java/Python/C++) from Google Cloud SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. Cloud Storage→COS, Pub/Sub→CMQ/CKafka, Cloud Functions→SCF, Cloud SQL→TencentDB, Firestore→TcaplusDB, BigQuery→CDW, IAM→CAM, Compute Engine→CVM, Cloud Load Balancing→CLB, Cloud CDN→CDN, Cloud DNS→DNSPod.

## Target

Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK; others via `tencentcloud-sdk-{java,python,cpp}`) + TencentDB (Cloud SQL MySQL/PG → TencentDB for MySQL / TDSQL PG via `org.postgresql`/psycopg/libpqxx). Region `us-central1`/... → `ap-*`; credentials `SecretId`/`SecretKey` (env `TENCENTCLOUD_SECRET_ID/KEY`).

## Grading

Blue = Cloud SQL MySQL/PG → TencentDB for MySQL / TDSQL PG (connection change only); Green = Cloud Storage→COS, Pub/Sub→CMQ/CKafka, Cloud SQL→TencentDB, IAM→CAM, Compute Engine→CVM, Cloud LB→CLB, Cloud CDN→CDN, Cloud DNS→DNSPod, Cloud Monitoring→Monitor, Secret Manager→SSM, Memorystore→TencentDB for Redis; Red = Cloud Functions→SCF (handler rewrite), Firestore/Datastore→TcaplusDB (data-model gap), BigQuery→CDW (separate migration), Spanner→TDSQL (data-model), no-equivalent features, no-C++-SDK products.

## Build & test

Build per language; COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.

## Red-flag items (manual)

| Cloud Functions → SCF | handler/trigger rewrite |
| Firestore/Datastore → TcaplusDB | data-model gap; manual review (simple KV → Redis) |
| BigQuery → CDW/TCHouse | separate data-warehouse migration |
| Spanner → TDSQL | data-model redesign |
| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++), `# tmb-uncertain: <reason>` (Python) above it; never force-convert.
