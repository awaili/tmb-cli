# aliyun-sdk-to-tencent -- target specifics

Migrate application code (Java/Python/C++) from Alibaba Cloud SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. OSS→COS, MQ(RocketMQ)→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM, STS→STS. Same shape as the AWS recipe, sourced from Alibaba Cloud.

## Target

Tencent Cloud SDK (COS via `com.qcloud:cos_api` / `cos-python-sdk-v5` / COS C++ SDK; others via `tencentcloud-sdk-{java,python,cpp}`) + TencentDB. Region `cn-hangzhou`/... → `ap-*`; credentials `SecretId`/`SecretKey`.

## Grading

Blue = MySQL → TencentDB for MySQL (connection change only); Green = OSS→COS, Alibaba MQ→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM, STS→STS, Oracle JDBC→TDSQL PG; Red = FC→SCF handler rewrite, no-equivalent features, no-C++-SDK products.

## Build & test

Build per language; COS STS round-trip; TencentDB connectivity; **residual source-SDK scan = 0**.

## Red-flag items (manual)

| FC → SCF | handler/trigger rewrite |
| no Tencent equivalent | keep behind flag + tmb-uncertain |
| no C++ SDK for a product | HTTP API wrapper or move to Java/Python |

Preserve each red item verbatim and add `// tmb-uncertain: <reason>` (Java/C++), `# tmb-uncertain: <reason>` (Python) above it; never force-convert.
