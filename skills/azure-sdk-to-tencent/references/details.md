# azure-sdk-to-tencent -- target specifics

Migrate application code (Java/Python/C++) from Azure SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. Blob Storage→COS, Queue/Service Bus→CMQ, Event Hubs→CKafka, Azure Functions→SCF, Azure SQL→TencentDB, Cosmos DB→TcaplusDB, Entra ID→CAM, VM→CVM, Load Balancer→CLB, CDN→CDN, Azure DNS→DNSPod.

## Target

Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK; others via `tencentcloud-sdk-{java,python,cpp}`) + TencentDB (Azure SQL → TencentDB for SQL Server same-dialect, or TDSQL PG with T-SQL→PL/pgSQL; Azure DB for MySQL/PG → TencentDB for MySQL / TDSQL PG). Region `eastus`/... → `ap-*`; credentials `SecretId`/`SecretKey` (env `TENCENTCLOUD_SECRET_ID/KEY`).

## Grading

Blue = Azure DB for MySQL/PG → TencentDB for MySQL / TDSQL PG (connection change only); Green = Blob Storage→COS, Queue/Service Bus→CMQ, Event Hubs→CKafka, Azure DB→TencentDB, VM→CVM, Load Balancer→CLB, CDN→CDN, Azure DNS→DNSPod, Azure Monitor→Monitor, Key Vault→SSM, Redis Cache→TencentDB for Redis; Red = Azure Functions→SCF (handler rewrite), Cosmos DB→TcaplusDB (data-model gap), Entra ID/AD→CAM (identity model differs), Azure SQL→TDSQL PG (T-SQL dialect conversion), no-equivalent features, no-C++-SDK products.

## Build & test

Build per language; COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.

## Red-flag items (manual)

| Azure Functions → SCF | handler/trigger rewrite |
| Cosmos DB → TcaplusDB | data-model gap; manual review (simple KV → Redis) |
| Entra ID / AD → CAM | identity model differs; redesign auth |
| Azure SQL → TDSQL PG | T-SQL → PL/pgSQL dialect conversion (use sqlserver-to-tdsql-pg skill) |
| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++), `# tmb-uncertain: <reason>` (Python) above it; never force-convert.
