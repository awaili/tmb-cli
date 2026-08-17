# aliyun-sdk-to-tencent -- target specifics

Migrate application code (Java/Python/C++/Go/JS/C#/PHP/Ruby) from Alibaba Cloud SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. OSS→COS, MQ(RocketMQ)→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM, STS→STS. Same shape as the AWS recipe, sourced from Alibaba Cloud.

## Target

Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK / `github.com/tencentyun/cos-go-sdk-v5` / `cos-nodejs-sdk-v5` / `Tencent.QCloud.Cos.Sdk` / `qcloud/cos-sdk-v5`; others via `tencentcloud-sdk-{java,python,cpp,go,javascript,csharp,php,ruby}`) + TencentDB. Region `cn-hangzhou`/... → `ap-*`; credentials `SecretId`/`SecretKey`.

## Grading

### Blue (keep verbatim / connection-only)
- MySQL → TencentDB for MySQL — connection change only.

### Green (auto-convert)
- OSS → COS
- Alibaba MQ (RocketMQ) → CKafka / CMQ
- FC → SCF
- RDS → TencentDB
- RAM → CAM; STS → STS
- Oracle JDBC → TDSQL PG

### Red (manual — preserve + `tmb-uncertain`)
- FC → SCF — handler/trigger rewrite
- no Tencent equivalent — keep behind flag
- no C++ SDK for a product — HTTP API wrapper or move to Java/Python

## Build & test

Build per language; COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.

## Red-flag items (manual)

| FC → SCF | handler/trigger rewrite |
| no Tencent equivalent | keep behind flag + tmb-uncertain |
| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby) above it; never force-convert.
