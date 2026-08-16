# aws-sdk-to-tencent -- target specifics

Migrate application code (Java/Python/C++) from AWS SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. S3→COS, SQS/SNS→CMQ, Kinesis→CKafka, SES→SES, SMS→SMS, RDS/Aurora→TencentDB, IAM/STS→CAM/STS, EC2→CVM, ELB→CLB, CloudWatch→Monitor, CloudFront→CDN, Route53→DNSPod.

## Target

Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK; others via `tencentcloud-sdk-{java,python,cpp}`) + TencentDB (Oracle → TDSQL PG via `org.postgresql`/TDSQL PG Connector). Region `ap-*`; credentials `SecretId`/`SecretKey` (env `TENCENTCLOUD_SECRET_ID/KEY`).

## Grading

Blue = MySQL JDBC → TencentDB for MySQL (URL change only); Green = S3→COS, SQS/SNS→CMQ, Kinesis→CKafka, SES/SMS, RDS→TencentDB, IAM/STS→CAM/STS, EC2→CVM, ELB→CLB, CloudWatch→Monitor, CloudFront→CDN, Route53→DNSPod, Oracle JDBC→TDSQL PG; Red = DynamoDB→TcaplusDB (data-model gap), Lambda→SCF (handler rewrite), no-equivalent features, no-C++-SDK products.

## Build & test

Build per language (`mvn -q compile` / `python -m compileall -q` / `cmake --build`); COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.

## Red-flag items (manual)

| DynamoDB → TcaplusDB | data-model gap; manual review (simple KV → Redis) |
| Lambda → SCF | handler/trigger rewrite |
| no Tencent equivalent | keep behind flag + tmb-uncertain |
| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++), `# tmb-uncertain: <reason>` (Python) above it; never force-convert.
