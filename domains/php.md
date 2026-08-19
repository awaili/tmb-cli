# Domain guide — PHP (migrate onto Tencent Cloud)

> Injected into `{{DOMAIN_GUIDE}}`. Covers `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `gcp-sdk-to-tencent` / `azure-sdk-to-tencent` / `onprem-to-tencent` / `lang-modernize`.

## Target

PHP application: switch cloud-service calls from AWS/Alibaba/GCP/Azure PHP SDKs to **Tencent Cloud SDKs**, retarget the database to **TencentDB**. Behavior preserved; only infrastructure calls and connection config change. PHP 5.6+ (SDK); the migration often pairs with a PHP 5→8 version bump (`lang-modernize`).

## Dependency switch (composer.json → plan `build_changes`)

**Remove:**
- AWS: `aws/aws-sdk-php` (namespace `Aws\S3\S3Client`)
- Alibaba: `aliyuncs/oss-sdk-php` / `oss-sdk` (namespace `OSS\OssClient`), `aliyun-openapi-php-sdk`
- GCP: `google/cloud-storage`, `google/cloud-*` (namespace `Google\Cloud\Storage\StorageClient`)
- Azure: `microsoft/azure-storage-blob` (namespace `MicrosoftAzure\Storage\Blob\BlobRestProxy`), `azure-storage-blob` legacy

**Add** (only products actually used):
- Common TC-API products: `tencentcloud/tencentcloud-sdk-php` (full) **or** the per-product package `tencentcloud/cvm`/`tencentcloud/cdb`/`tencentcloud/ckafka`/`tencentcloud/scf`/`tencentcloud/cmq`/`tencentcloud/redis`/`tencentcloud/ses`/`tencentcloud/sms`/`tencentcloud/vpc`/`tencentcloud/cdn`/`tencentcloud/clb`/`tencentcloud/cam`/`tencentcloud/sts`/`tencentcloud/monitor`. Choose ONE (full vs per-product), do not mix. Namespace `TencentCloud\<Product>\V<date>`, `TencentCloud\Common\Credential`. PHP 5.6+, requires ext-curl.
- **COS (object storage) is separate**: `qcloud/cos-sdk-v5` (Composer, v2.*). Namespace `Qcloud\Cos\Client`. PHP 5.6+ (v1.3 for 5.3–5.6); ext-curl/json/simplexml/mbstring.
- DB driver: Oracle `ext-oci8` (`oci_connect`/`oci_parse`) → TDSQL PG `ext-pdo_pgsql` (`PDO::pgsql`)/`pg_connect`; MySQL `ext-mysqli`/`ext-pdo_mysql` → TencentDB for MySQL unchanged. PDO abstraction stays — only the DSN/driver changes.

## Cloud-service call mapping (AWS → Tencent Cloud)

| AWS | Tencent Cloud | SDK / notes |
|---|---|---|
| S3 (`$s3 = new S3Client([...])`) | COS (`new Qcloud\Cos\Client([...])`) | `qcloud/cos-sdk-v5`; `$cos->putObject(['Bucket'=>'name-1250000000','Key','Body'])`; region `ap-xxx`; `secretId`/`secretKey` |
| DynamoDB | TcaplusDB / TencentDB for Redis | **red**: data-model/API gap; simple KV → Redis |
| SQS / SNS | CMQ | `tencentcloud-sdk-php` cmq |
| Kinesis | CKafka | Kafka protocol; `php-kafka`/`ext-rdkafka` to CKafka endpoints |
| Lambda | SCF | **red**: handler/event model differs |
| SES | Tencent SES | `tencentcloud-sdk-php` ses |
| SMS (via SNS) | Tencent SMS | `tencentcloud-sdk-php` sms |
| RDS/Aurora | TencentDB (CDB) | change connection; `tencentcloud-sdk-php` cdb |
| CloudWatch | Cloud Monitor | `tencentcloud-sdk-php` monitor |
| IAM / STS | CAM / STS | `tencentcloud-sdk-php` cam / sts |
| EC2 | CVM | `tencentcloud-sdk-php` cvm |
| ELB / Route53 / CloudFront | CLB / DNSPod / CDN | clb/dnspod/cdn |

Alibaba mapping is isomorphic: OSS→COS, MQ (RocketMQ)→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM, STS→STS.

## GCP source mappings (`gcp-sdk-to-tencent`)

**Dependency switch**: remove `google/cloud-*` (e.g. `google/cloud-storage`, `google/cloud-pubsub`); add Tencent Cloud equivalents as above.

| GCP | Tencent Cloud | notes |
|---|---|---|
| Cloud Storage (`StorageClient`) | COS (`Qcloud\Cos\Client`) | same COS usage |
| Pub/Sub | CMQ (topic) / CKafka (streaming) | cmq / rdkafka |
| Cloud Functions | SCF | **red**: handler/event rewrite |
| Cloud SQL (MySQL/PG) | TencentDB for MySQL / TDSQL PG | connection/dialect retarget |
| Firestore / Datastore | TcaplusDB / Redis | **red**: data-model gap |
| BigQuery | CDW/TCHouse | **red**: separate migration |
| Memorystore (Redis) | TencentDB for Redis | `predis`/`phpredis` unchanged, retarget |
| IAM / Compute / LB / CDN / DNS | CAM / CVM / CLB / CDN / DNSPod | cam/cvm/clb/cdn/dnspod |
| Secret Manager | SSM | ssm |

## Azure source mappings (`azure-sdk-to-tencent`)

**Dependency switch**: remove `microsoft/azure-storage-blob` (`BlobRestProxy`) and `azure-storage-*` legacy; add Tencent Cloud equivalents.

| Azure | Tencent Cloud | notes |
|---|---|---|
| Blob Storage (`BlobRestProxy`) | COS (`Qcloud\Cos\Client`) | same COS usage |
| Queue Storage / Service Bus | CMQ (queue/topic) / CKafka | cmq / rdkafka |
| Event Hubs | CKafka | rdkafka |
| Azure Functions | SCF | **red**: handler rewrite |
| Azure SQL | TencentDB for SQL Server (same dialect) or TDSQL PG (T-SQL→PL/pgSQL) | dialect decision |
| Azure DB for MySQL/PG | TencentDB for MySQL / TDSQL PG | connection retarget |
| Cosmos DB | TcaplusDB / Redis | **red**: data-model gap |
| Entra ID / AD | CAM | **red**: identity model differs |
| VM / Load Balancer / CDN / DNS | CVM / CLB / CDN / DNSPod | cvm/clb/cdn/dnspod |
| Key Vault | SSM | ssm |

Region mapping: GCP `us-central1`/`europe-west1` → Tencent `ap-guangzhou`/...; Azure `eastus`/`westeurope` → `ap-*`.

## Configuration and credentials

- Region: `ap-guangzhou`/`ap-shanghai`/`ap-beijing`/... (replaces AWS `us-east-1`, Alibaba `cn-hangzhou`, GCP `us-central1`, Azure `eastus`).
- Credentials: env vars `TENCENTCLOUD_SECRET_ID`/`TENCENTCLOUD_SECRET_KEY` read via `getenv('TENCENTCLOUD_SECRET_ID')` (replaces AWS `AWS_KEY`/`AWS_SECRET`, Alibaba `ALIBABACLOUD_ACCESS_KEY_ID`, Azure `AZURE_*`).

## Tencent Cloud SDK usage reference (target)

When the recipe requires an SDK swap, emit real Tencent Cloud SDK code per these patterns; do not invent API shapes. For `onprem-to-tencent` data-plane retarget (Kafka/Redis/MySQL/ES), keep the existing client library and only change endpoints/credentials — do not swap to a Tencent SDK.

**COS** (`qcloud/cos-sdk-v5`, namespace `Qcloud\Cos`):
```php
require 'vendor/autoload.php';

$cosClient = new Qcloud\Cos\Client(array(
    'region'      => 'ap-guangzhou',
    'scheme'      => 'https',
    'credentials' => array(
        'secretId'  => getenv('TENCENTCLOUD_SECRET_ID'),
        'secretKey' => getenv('TENCENTCLOUD_SECRET_KEY'),
    ),
));

// upload (stream or string body)
$cosClient->putObject(array(
    'Bucket' => 'bucket-1250000000',   // BucketName-APPID
    'Key'    => 'key',
    'Body'   => fopen($localPath, 'rb'),
));
$result = $cosClient->getObject(array('Bucket' => 'bucket-1250000000', 'Key' => 'key'));
$cosClient->deleteObject(array('Bucket' => 'bucket-1250000000', 'Key' => 'key'));
```
For app-side COS, fetch temp credentials via STS (`tencentcloud-sdk-php` sts) and pass `token` in `credentials` (`secretId`/`secretKey`/`token`). For files >5GB use `Upload` (auto-multipart).

**Common TC-API products** (`tencentcloud/tencentcloud-sdk-php`):
```php
require 'vendor/autoload.php';

use TencentCloud\Cvm\V20170312\CvmClient;
use TencentCloud\Cvm\V20170312\Models\DescribeInstancesRequest;
use TencentCloud\Common\Credential;
use TencentCloud\Common\Profile\ClientProfile;
use TencentCloud\Common\Profile\HttpProfile;

$cred = new Credential(getenv('TENCENTCLOUD_SECRET_ID'), getenv('TENCENTCLOUD_SECRET_KEY'));
$httpProfile = new HttpProfile();
$httpProfile->setEndpoint('cvm.tencentcloudapi.com');
$clientProfile = new ClientProfile();
$clientProfile->setHttpProfile($httpProfile);

$client = new CvmClient($cred, 'ap-guangzhou', $clientProfile);
$resp = $client->DescribeInstances(new DescribeInstancesRequest());
print_r($resp->toJsonString());
```
All products follow this shape: `new <Product>Client($cred, $region, $clientProfile?)`, endpoint `<product>.tencentcloudapi.com`, typed `Request`/`Response` models (`$resp->toJsonString()` or public fields). Same for `cdb`/`ckafka`/`scf`/`cmq`/`redis`/`ses`/`sms`/`vpc`/`clb`/`cam`/`sts`/`monitor`.

## Database connection (convert SQL alongside `domains/sql.md`)

- Oracle: `oci_connect($user,$pass,$host:1521/sid)` / `oci_parse`/`oci_execute` → TDSQL PG `new PDO('pgsql:host=<tdsql-pg-host>;port=5432;dbname=db', $user, $pass)` (or `pg_connect`). The query/prepare/execute call sites move from `oci_*` to PDO/`pg_*` — a small wrapper change, not a full rewrite.
- MySQL: `new PDO('mysql:host=h;dbname=db', $u, $p)` / `mysqli_connect` → TencentDB for MySQL, driver unchanged; only host/creds change.
- Laravel/Eloquent/Doctrine: `oracle` driver → `pgsql`; ORM query builder stays; raw `DB::statement(...)`/`DB::select(...)` Oracle SQL converts per `domains/sql.md`.
- PHP 7.x `As` module keyword conflict with the Autoscaling (`as`) product — use the `Autoscaling` module alias or PHP 8.

## onprem-to-tencent (self-hosted → Tencent managed)

For `onprem-to-tencent`, the data-plane client library usually stays the same — only endpoint/credentials/region retarget. Swap to a Tencent SDK only for COS and control-plane.

| Self-hosted | Tencent managed | client lib | change |
|---|---|---|---|
| self-hosted MySQL/PG | TencentDB for MySQL / TDSQL PG | `mysqli`/`PDO_MYSQL`/`PDO_PGSQL` unchanged | connection params/region |
| self-hosted Kafka | CKafka | `ext-rdkafka` / `php-kafka` unchanged | bootstrap + SASL |
| self-hosted Redis | TencentDB for Redis | `predis` / `phpredis` unchanged | host/port/creds |
| self-hosted ES | Tencent Cloud ES | `elasticsearch-php` unchanged | endpoint |
| self-hosted RabbitMQ | TDMQ for RabbitMQ | `php-amqplib` unchanged | host/vhost/user/password |
| self-hosted MongoDB | TencentDB for MongoDB | `mongodb/mongodb` unchanged | connection string retarget |
| self-hosted object store | COS | switch to `qcloud/cos-sdk-v5` | SDK swap + bucket/region |
| MinIO / S3-compatible store | COS | switch `minio/minio-php` → `qcloud/cos-sdk-v5` | SDK swap + bucket/region |
| self-hosted Memcached | TencentDB for Redis | switch `memcached`/`Memcache` → `predis`/`phpredis` | cache API swap |
| Laravel scheduler / cron | SCF timer / TKE CronJob | code unchanged | multi-replica: redis cache lock or TKE CronJob, else replicas:1 (see container.md stateless) |

Connection retarget goes in `build_changes` on files that EXIST in the source tree, or as a `green` item on the source file that holds the literal — never on an invented config file.
**Retargeting rule**: never keep a self-hosted host as a fallback default (`$host = getenv('DB_HOST') ?: '127.0.0.1'`) — the gate fails on any literal self-hosted endpoint. Use a placeholder (`<tencentdb-host>`) or require the env var (no `?: '127.0.0.1'` fallback).
**Inline-literal rule**: if endpoints/credentials are hardcoded inline (e.g. `new PDO('mysql:host=127.0.0.1;dbname=db', ...)`, `new Predis\Client(['host'=>'127.0.0.1'])`, `$kafka->connect('localhost:9092')`), edit that inline literal in place to the Tencent managed-service endpoint + auth; emit a `green` item on THAT file. Do NOT mark it `blue`/"keep verbatim" and do NOT invent a new `config.php`/`.env` that doesn't exist in source.

## Embedded SQL scan locations (convert per `domains/sql.md`)

Scan and convert in the application scope (`obj_type: "embedded"`): `PDO::query`/`prepare`/`exec` raw strings, `mysqli_query`, Laravel `DB::select`/`DB::statement`/`DB::raw`, Doctrine `createQuery`/native query, `pg_query`. Under TDSQL PG Oracle-compatibility mode keep Oracle SQL verbatim (blue); under PostgreSQL mode apply `domains/sql.md` mappings. Red items are preserved with `// tmb-uncertain: <reason>` (PHP uses `//` line comments).

## Language-version upgrade (`lang-modernize`, only when CHANGE_SPEC includes it)

PHP 5 → 8 (bump `composer.json` `php` constraint + `engine` directives): `mysql_*`/`mysql_connect`→`mysqli`/PDO (removed in PHP 7); `ereg`/`split`→`preg_match`/`explode`; `create_function`→closures/arrow functions; `__autoload`→`spl_autoload_register`; `each()` removed→`foreach`; `magic_quotes`; `assert()` string form deprecated; adopt typed properties, `match` expression, named arguments, `readonly` properties, constructor property promotion, union/intersection types, `str_contains`/`str_starts_with`/`str_ends_with` over `strpos` idioms, nullsafe operator `?->`, `null` coalescing `??`. Watch for PHP 7/8 breaking changes (`each`, `create_function`, `money_format`, removed extensions, fatal-error promotion of warnings).

## Red-flag items (manual)

SCF handler/trigger rewrite, DynamoDB/Cosmos DB→TcaplusDB data-model gap, Entra ID/AD→CAM identity-model differences, Oracle-specific SQL in raw query strings, `oci_*`→PDO is a call-site rewrite (green but review), PHP 7 `As`/Autoscaling keyword conflict, features with no Tencent PHP SDK (fall back to a thin HTTP API wrapper). On-prem: RabbitMQ plugins/management-API unsupported by TDMQ; NFS POSIX semantics on COS/CFS; custom Prometheus exporters.

## Verification

- Build: `php -l` (lint each file) / `composer dump-autoload`; tests `composer test` / `phpunit`; static `phpstan`/`psalm`.
- Self-heal: feed lint/parse errors back; **never revert to the old SDK** to clear an error — find the correct Tencent Cloud SDK usage instead.