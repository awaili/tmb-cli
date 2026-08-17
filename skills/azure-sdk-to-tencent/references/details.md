# azure-sdk-to-tencent -- target specifics

Migrate application code (Java/Python/C++/Go/JS/C#/PHP/Ruby) from Azure SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. Blob Storage→COS, Queue/Service Bus→CMQ, Event Hubs→CKafka, Azure Functions→SCF, Azure SQL→TencentDB, Cosmos DB→TcaplusDB, Entra ID→CAM, VM→CVM, Load Balancer→CLB, CDN→CDN, Azure DNS→DNSPod.

## Target

Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK / `github.com/tencentyun/cos-go-sdk-v5` / `cos-nodejs-sdk-v5` / `Tencent.QCloud.Cos.Sdk` / `qcloud/cos-sdk-v5`; others via `tencentcloud-sdk-{java,python,cpp,go,javascript,csharp,php,ruby}`) + TencentDB (Azure SQL → TencentDB for SQL Server same-dialect, or TDSQL PG with T-SQL→PL/pgSQL; Azure DB for MySQL/PG → TencentDB for MySQL / TDSQL PG). Region `eastus`/... → `ap-*`; credentials `SecretId`/`SecretKey` (env `TENCENTCLOUD_SECRET_ID/KEY`).

## Grading

### Blue (keep verbatim / connection-only)
- Azure DB for MySQL/PG → TencentDB for MySQL / TDSQL PG — connection change only.

### Green (auto-convert)
- Blob Storage → COS
- Queue / Service Bus → CMQ
- Event Hubs → CKafka
- Azure DB → TencentDB
- VM → CVM; Load Balancer → CLB
- CDN → CDN; Azure DNS → DNSPod
- Azure Monitor → Monitor; Key Vault → SSM
- Redis Cache → TencentDB for Redis

### Red (manual — preserve + `tmb-uncertain`)
- Azure Functions → SCF — handler/trigger rewrite
- Cosmos DB → TcaplusDB — data-model gap (simple KV → Redis)
- Entra ID / AD → CAM — identity model differs; redesign auth
- Azure SQL → TDSQL PG — T-SQL → PL/pgSQL dialect conversion (use `sqlserver-to-tdsql-pg`)
- no Tencent equivalent — keep behind flag
- no C++ SDK for a product — HTTP API wrapper or move to Java/Python

## Build & test

Build per language; COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.

## Red-flag items (manual)

| Azure Functions → SCF | handler/trigger rewrite |
| Cosmos DB → TcaplusDB | data-model gap; manual review (simple KV → Redis) |
| Entra ID / AD → CAM | identity model differs; redesign auth |
| Azure SQL → TDSQL PG | T-SQL → PL/pgSQL dialect conversion (use sqlserver-to-tdsql-pg skill) |
| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby) above it; never force-convert.
