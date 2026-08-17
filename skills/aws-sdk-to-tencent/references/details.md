# aws-sdk-to-tencent -- target specifics

Migrate application code (Java/Python/C++/Go/JS/C#/PHP/Ruby) from AWS SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. S3→COS, SQS/SNS→CMQ, Kinesis→CKafka, SES→SES, SMS→SMS, RDS/Aurora→TencentDB, IAM/STS→CAM/STS, EC2→CVM, ELB→CLB, CloudWatch→Monitor, CloudFront→CDN, Route53→DNSPod.

## Target

Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK / `github.com/tencentyun/cos-go-sdk-v5` / `cos-nodejs-sdk-v5` / `Tencent.QCloud.Cos.Sdk` / `qcloud/cos-sdk-v5`; others via `tencentcloud-sdk-{java,python,cpp,go,javascript,csharp,php,ruby}`) + TencentDB (Oracle → TDSQL PG via `org.postgresql`/TDSQL PG Connector). Region `ap-*`; credentials `SecretId`/`SecretKey` (env `TENCENTCLOUD_SECRET_ID/KEY`).

## Grading

### Blue (keep verbatim / URL-only)
- MySQL JDBC → TencentDB for MySQL — connection URL change only.

### Green (auto-convert)
- S3 → COS (`COSClient`)
- SQS / SNS → CMQ
- Kinesis → CKafka
- SES → SES; SMS → SMS
- RDS / Aurora → TencentDB
- IAM / STS → CAM / STS
- EC2 → CVM; ELB → CLB
- CloudWatch → Monitor; CloudFront → CDN; Route53 → DNSPod
- Oracle JDBC → TDSQL PG

### Red (manual — preserve + `tmb-uncertain`)
- DynamoDB → TcaplusDB — data-model gap (simple KV → Redis)
- Lambda → SCF — handler/trigger rewrite
- no Tencent equivalent — keep behind flag
- no C++ SDK for a product — HTTP API wrapper or move to Java/Python

## Build & test

Build per language (`mvn -q compile` / `python -m compileall -q` / `cmake --build` / `go build ./...`); COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.

## Red-flag items (manual)

| DynamoDB → TcaplusDB | data-model gap; manual review (simple KV → Redis) |
| Lambda → SCF | handler/trigger rewrite |
| no Tencent equivalent | keep behind flag + tmb-uncertain |
| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++/Go/JS/C#/PHP), `# tmb-uncertain: <reason>` (Python/Ruby) above it; never force-convert.
