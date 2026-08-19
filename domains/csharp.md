# Domain guide — C# / .NET (migrate onto Tencent Cloud)

> Injected into `{{DOMAIN_GUIDE}}`. Covers `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `gcp-sdk-to-tencent` / `azure-sdk-to-tencent` / `onprem-to-tencent` / `lang-modernize`.

## Target

.NET application (C#): switch cloud-service calls from AWS/Alibaba/GCP/Azure .NET SDKs to **Tencent Cloud SDKs**, retarget the database to **TencentDB**. Behavior preserved; only infrastructure calls and connection config change. Targets .NET (Core) / .NET Framework; the Tencent SDK is .NET Standard 2.0 (works on .NET Framework 4.5+ and .NET Core 2.1+).

## Dependency switch (.csproj / packages.config / PackageReference → plan `build_changes`)

**Remove:**
- AWS: `AWSSDK.S3`, `AWSSDK.*` (NuGet); namespace `Amazon.S3`, `Amazon.S3.Transfer`
- Alibaba: `Aliyun.OSS` (NuGet `Aliyun.OSS.SDK.Net`); `aliyun-net-sdk-core`
- GCP: `Google.Cloud.Storage.V1`, `Google.Cloud.*`
- Azure: `Azure.Storage.Blobs`, `Azure.Identity`, `Azure.*` / legacy `Microsoft.Azure.Storage.Blob`, `Microsoft.WindowsAzure.Storage`

**Add** (only products actually used):
- Common TC-API products: `TencentCloudSDK` (full) **or** the per-product package `TencentCloudSDK.Cvm`/`.Cdb`/`.Ckafka`/`.Scf`/`.Cmq`/`.Redis`/`.Ses`/`.Sms`/`.Vpc`/`.Cdn`/`.Clb`/`.Cam`/`.Sts`/`.Monitor`. Choose ONE (full vs per-product), do not mix. Namespace `TencentCloud.<Product>.V<date>` + `TencentCloud.<Product>.V<date>.Models`.
- **COS (object storage) is separate**: `Tencent.QCloud.Cos.Sdk` (NuGet, v5.4.*). Namespace `COSXML`, `COSXML.Auth`, `COSXML.Model.Object`.
- DB driver: Oracle `Oracle.ManagedDataAccess` (ODP.NET) → TDSQL PG `Npgsql`; MySQL `MySql.Data`/`MySqlConnector` → TencentDB for MySQL unchanged. EF Core: `Oracle.EntityFrameworkCore` → `Npgsql.EntityFrameworkCore.PostgreSQL`; EF6 `Oracle.ManagedDataAccess.EntityFramework` → EF Core + Npgsql (framework migration, often red).

## Cloud-service call mapping (AWS → Tencent Cloud)

| AWS | Tencent Cloud | SDK / notes |
|---|---|---|
| S3 (`AmazonS3Client` / `TransferUtility`) | COS (`CosXmlServer`) | `Tencent.QCloud.Cos.Sdk`; `PutObjectRequest(bucket,key,path)` + `cosXml.PutObject(req)`; bucket `BucketName-APPID`; region `ap-xxx`; `DefaultQCloudCredentialProvider` |
| DynamoDB | TcaplusDB / TencentDB for Redis | **red**: data-model/API gap; simple KV → Redis |
| SQS / SNS | CMQ | `TencentCloudSDK.Cmq` |
| Kinesis | CKafka | Kafka protocol; `Confluent.Kafka` to CKafka endpoints |
| Lambda | SCF | **red**: handler/event model differs |
| SES | Tencent SES | `TencentCloudSDK.Ses` |
| SMS (via SNS) | Tencent SMS | `TencentCloudSDK.Sms` |
| RDS/Aurora | TencentDB (CDB) | change connection; `TencentCloudSDK.Cdb` |
| CloudWatch | Cloud Monitor | `TencentCloudSDK.Monitor` |
| IAM / STS | CAM / STS | `TencentCloudSDK.Cam` / `.Sts` |
| EC2 | CVM | `TencentCloudSDK.Cvm` |
| ELB | CLB | `TencentCloudSDK.Clb` |
| Route53 | DNSPod | `TencentCloudSDK.Dnspod` |
| CloudFront | CDN | `TencentCloudSDK.Cdn` |

Alibaba mapping is isomorphic: OSS→COS, MQ (RocketMQ)→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM, STS→STS.

## GCP source mappings (`gcp-sdk-to-tencent`)

**Dependency switch**: remove `Google.Cloud.*` (e.g. `Google.Cloud.Storage.V1`, `Google.Cloud.PubSub.V1`, `Google.Cloud.BigQuery.V2`); add Tencent Cloud equivalents as above.

| GCP | Tencent Cloud | notes |
|---|---|---|
| Cloud Storage (`StorageClient`) | COS (`CosXmlServer`) | same COS usage |
| Pub/Sub | CMQ (topic) / CKafka (streaming) | cmq / Confluent.Kafka |
| Cloud Functions | SCF | **red**: handler/event rewrite |
| Cloud SQL (MySQL/PG) | TencentDB for MySQL / TDSQL PG | connection/dialect retarget |
| Firestore / Datastore | TcaplusDB / Redis | **red**: data-model gap |
| BigQuery | CDW/TCHouse | **red**: separate migration |
| Memorystore (Redis) | TencentDB for Redis | `StackExchange.Redis` unchanged, retarget |
| IAM / Compute Engine / LB / CDN / DNS | CAM / CVM / CLB / CDN / DNSPod | cam/cvm/clb/cdn/dnspod |
| Secret Manager | SSM | ssm |

## Azure source mappings (`azure-sdk-to-tencent`)

**Dependency switch**: remove `Azure.*` (e.g. `Azure.Storage.Blobs`, `Azure.Identity`, `Azure.Messaging.ServiceBus`, `Azure.Messaging.EventHubs`) and legacy `Microsoft.Azure.Storage.*`/`Microsoft.WindowsAzure.Storage.*`; add Tencent Cloud equivalents.

| Azure | Tencent Cloud | notes |
|---|---|---|
| Blob Storage (`BlobServiceClient`) | COS (`CosXmlServer`) | same COS usage |
| Queue Storage / Service Bus | CMQ (queue/topic) / CKafka | cmq / Confluent.Kafka |
| Event Hubs | CKafka | Confluent.Kafka |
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
- Credentials: env vars `TENCENTCLOUD_SECRET_ID`/`TENCENTCLOUD_SECRET_KEY` read via `Environment.GetEnvironmentVariable("TENCENTCLOUD_SECRET_ID")` (replaces AWS `AWSProfile`/`CredentialProfileStoreChain`, Azure `DefaultAzureCredential`/`AZURE_*`, GCP `GOOGLE_APPLICATION_CREDENTIALS`).

## Tencent Cloud SDK usage reference (target)

When the recipe requires an SDK swap, emit real Tencent Cloud SDK code per these patterns; do not invent API shapes. For `onprem-to-tencent` data-plane retarget (Kafka/Redis/MySQL/ES), keep the existing client library and only change endpoints/credentials — do not swap to a Tencent SDK.

**COS** (`Tencent.QCloud.Cos.Sdk`, namespace `COSXML`):
```csharp
using COSXML;
using COSXML.Auth;
using COSXML.Model.Object;

var config = new CosXmlConfig.Builder()
    .SetRegion("ap-guangzhou")
    .IsHttps(true)
    .Build();
var provider = new DefaultQCloudCredentialProvider(
    Environment.GetEnvironmentVariable("TENCENTCLOUD_SECRET_ID"),
    Environment.GetEnvironmentVariable("TENCENTCLOUD_SECRET_KEY"),
    durationSecond: 600);
CosXml cosXml = new CosXmlServer(config, provider);

var putReq = new PutObjectRequest("bucket-1250000000", "key", localFilePath);
PutObjectResult result = cosXml.PutObject(putReq);
GetObjectResult get = cosXml.GetObject(new GetObjectRequest("bucket-1250000000", "key", localDownloadPath));
cosXml.DeleteObject(new DeleteObjectRequest("bucket-1250000000", "key"));
```
Bucket must be `BucketName-APPID`. For app-side COS, fetch temp credentials via STS (`TencentCloudSDK.Sts`) and use a `QCloudCredentialProvider` that returns the temp key + token + expiry.

**Common TC-API products** (`TencentCloudSDK` / `TencentCloudSDK.<Product>`):
```csharp
using TencentCloud.Common;
using TencentCloud.Common.Profile;
using TencentCloud.Cvm.V20170312;
using TencentCloud.Cvm.V20170312.Models;

var cred = new Credential {
    SecretId = Environment.GetEnvironmentVariable("TENCENTCLOUD_SECRET_ID"),
    SecretKey = Environment.GetEnvironmentVariable("TENCENTCLOUD_SECRET_KEY"),
};
var httpProfile = new HttpProfile { Endpoint = "cvm.tencentcloudapi.com" };
var clientProfile = new ClientProfile { HttpProfile = httpProfile };

var client = new CvmClient(cred, "ap-guangzhou", clientProfile);
var resp = client.DescribeInstancesSync(new DescribeInstancesRequest { Limit = 10 });
```
All products follow this shape: `new <Product>Client(cred, region, clientProfile)`, endpoint `<product>.tencentcloudapi.com`, typed `Request`/`Response` models; sync methods carry a `Sync` suffix, async methods return `Task<T>`. Same for `cdb`/`ckafka`/`scf`/`cmq`/`redis`/`ses`/`sms`/`vpc`/`clb`/`cam`/`sts`/`monitor`.

## Database connection (convert SQL alongside `domains/sql.md`)

- Oracle: `new OracleConnection("User Id=u;Password=p;Data Source=host:1521/sid")` (`Oracle.ManagedDataAccess`) → TDSQL PG `new NpgsqlConnection("Host=<tdsql-pg-host>;Port=5432;Database=db;Username=u;Password=p")`.
- MySQL: `new MySqlConnection("Server=host;Database=db;Uid=u;Pwd=p;")` (`MySql.Data`/`MySqlConnector`) → TencentDB for MySQL, driver unchanged; only host/creds change.
- EF Core: `UseOracle(connStr)` → `UseNpgsql(connStr)`; the LINQ/DbContext call sites stay; raw `FromSqlRaw`/`ExecuteSqlRaw` Oracle SQL converts per `domains/sql.md`. EF6 (Entity Framework on .NET Framework) → EF Core is a framework migration (often **red**: EDMX, `ObjectContext`, lazy-load differences) — flag and keep `tmb-uncertain`.

## onprem-to-tencent (self-hosted → Tencent managed)

For `onprem-to-tencent`, the data-plane client library usually stays the same — only endpoint/credentials/region retarget. Swap to a Tencent SDK only for COS and control-plane.

| Self-hosted | Tencent managed | client lib | change |
|---|---|---|---|
| self-hosted MySQL/PG | TencentDB for MySQL / TDSQL PG | `MySqlConnector`/`Npgsql` unchanged | connection params/region |
| self-hosted Kafka | CKafka | `Confluent.Kafka` unchanged | bootstrap + SASL |
| self-hosted Redis | TencentDB for Redis | `StackExchange.Redis` unchanged | host/port/creds |
| self-hosted ES | Tencent Cloud ES | `Elastic.Clients.Elasticsearch`/`NEST` unchanged | endpoint |
| self-hosted RabbitMQ | TDMQ for RabbitMQ | `RabbitMQ.Client` unchanged | host/vhost/user/password |
| self-hosted MongoDB | TencentDB for MongoDB | `MongoDB.Driver` unchanged | connection string retarget |
| self-hosted object store | COS | switch to `Tencent.QCloud.Cos.Sdk` | SDK swap + bucket/region |
| MinIO / S3-compatible store | COS | switch `Minio` (MinIO .NET) → `Tencent.QCloud.Cos.Sdk` | SDK swap + bucket/region |
| self-hosted Memcached | TencentDB for Redis | switch `Enyim.Caching` → `StackExchange.Redis` | cache API swap |
| Hangfire/Quartz scheduler | SCF timer / TKE CronJob | code unchanged | multi-replica: RedLock.net/DistributedLock leader or TKE CronJob, else replicas:1 (see container.md stateless) |

Connection retarget goes in `build_changes` on files that EXIST in the source tree, or as a `green` item on the source file that holds the literal — never on an invented config file.
**Retargeting rule**: never keep a self-hosted host as a fallback default (`var host = Environment.GetEnvironmentVariable("DB_HOST") ?? "localhost"`) — the gate fails on any literal self-hosted endpoint. Use a placeholder (`<tencentdb-host>`) or require the env var (no `?? "localhost"` fallback).
**Inline-literal rule**: if endpoints/credentials are hardcoded inline (e.g. `new NpgsqlConnection("Host=127.0.0.1;...")`, `ConnectionMultiplexer.Connect("localhost:6379")`, `new ProducerConfig{ BootstrapServers="localhost:9092" }`), edit that inline literal in place to the Tencent managed-service endpoint + auth; emit a `green` item on THAT file. Do NOT mark it `blue`/"keep verbatim" and do NOT invent a new `appsettings.json`/`.env` that doesn't exist in source.

## Embedded SQL scan locations (convert per `domains/sql.md`)

Scan and convert in the application scope (`obj_type: "embedded"`): Dapper `connection.Query<T>("...")`, EF Core `FromSqlRaw`/`ExecuteSqlRaw`, ADO.NET `SqlCommand.CommandText` raw strings, NHibernate `CreateSQLQuery`. Under TDSQL PG Oracle-compatibility mode keep Oracle SQL verbatim (blue); under PostgreSQL mode apply `domains/sql.md` mappings. Red items are preserved with `// tmb-uncertain: <reason>`.

## Language-version upgrade (`lang-modernize`, only when CHANGE_SPEC includes it)

.NET Framework → .NET (Core/8): `Web.config`/`app.config` → `appsettings.json` + `IConfiguration`; `System.Web.Http.ApiController` → `ControllerBase` (ASP.NET Core); `GlobalConfiguration`/OWIN → `Microsoft.AspNetCore` pipeline; `ConfigurationManager.AppSettings` → `IConfiguration["..."]`/options pattern; `HttpContext.Current` → injected `HttpContext`; EF6 → EF Core (often red — see DB section); `WebForms`/`ASPX` → Razor Pages/MVC (red, separate rewrite); `App_Data`/`Server.MapPath` → content root; bump `<TargetFramework>` to `net8.0`; adopt `async`/`await` end-to-end (no `.Result`/`.Wait` deadlocks), top-level statements, nullable reference types (`<Nullable>enable</Nullable>`), `record`/`init`/pattern matching. Watch for Windows-only APIs (`System.Drawing`, registry, WCF) that need cross-platform replacements.

## Red-flag items (manual)

SCF handler/trigger rewrite, DynamoDB/Cosmos DB→TcaplusDB data-model gap, Entra ID/AD→CAM identity-model differences, Oracle-specific SQL in raw query strings, EF6→EF Core (EDMX/`ObjectContext`), ASP.NET WebForms→Razor, Windows-only APIs (`System.Drawing`, registry, MSMQ, WCF), features with no Tencent .NET SDK (fall back to a thin HTTP API wrapper). On-prem: RabbitMQ plugins/management-API unsupported by TDMQ; NFS POSIX semantics on COS/CFS; custom Prometheus exporters.

## Verification

- Build: `dotnet build` / `dotnet build -c Release`; tests `dotnet test`; lint `dotnet format --verify-no-changes`.
- Self-heal: feed compile errors back; **never revert to the old SDK** to clear an error — find the correct Tencent Cloud SDK usage instead.