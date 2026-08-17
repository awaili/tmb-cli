# Domain guide — JavaScript / TypeScript (Node.js) (migrate onto Tencent Cloud)

> Injected into `{{DOMAIN_GUIDE}}`. Covers `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `gcp-sdk-to-tencent` / `azure-sdk-to-tencent` / `onprem-to-tencent` / `lang-modernize`.

## Target

Node.js application (JavaScript / TypeScript): switch cloud-service calls from AWS/Alibaba/GCP/Azure Node SDKs to **Tencent Cloud SDKs**, retarget the database to **TencentDB**. Behavior preserved; only infrastructure calls and connection config change. Both CommonJS (`require`) and ESM (`import`) call sites are in scope.

## Dependency switch (package.json → plan `build_changes`)

**Remove:**
- AWS: `aws-sdk` (v2), `@aws-sdk/client-*` (v3), `@aws-sdk/*`
- Alibaba: `ali-oss`, `@alicloud/*` (e.g. `@alicloud/openapi-client`)
- GCP: `@google-cloud/storage`, `@google-cloud/pubsub`, `@google-cloud/*`
- Azure: `@azure/storage-blob`, `@azure/identity`, `@azure/*`

**Add** (only products actually used):
- Common TC-API products: `tencentcloud-sdk-nodejs` (full) **or** the per-product package `tencentcloud-sdk-nodejs-<product>` (e.g. `tencentcloud-sdk-nodejs-cvm`/`-cdb`/`-ckafka`/`-scf`/`-cmq`/`-redis`/`-ses`/`-sms`/`-vpc`/`-cdn`/`-clb`/`-cam`/`-sts`/`-monitor`). Choose ONE (full vs per-product), do not mix. Node 10+ required.
- **COS (object storage) is separate**: `cos-nodejs-sdk-v5` (npm). Node 9+ (v3.0+).
- DB driver: Oracle `oracledb` (node-oracledb) → TDSQL PG `pg` (or `pg-promise`); MySQL `mysql`/`mysql2` → TencentDB for MySQL driver unchanged. ORM (Sequelize/TypeORM/Prisma/Drizzle) stays — only the dialect/connection config retargets.

## Cloud-service call mapping (AWS → Tencent Cloud)

| AWS | Tencent Cloud | SDK / notes |
|---|---|---|
| S3 (`S3Client`/`aws-sdk` S3) | COS (`new COS({SecretId,SecretKey})`) | `cos-nodejs-sdk-v5`; `cos.putObject/getObject/deleteObject({Bucket:'name-1250000000',Region,Key,Body})`; bucket `BucketName-APPID`; callback/Promise/async |
| DynamoDB | TcaplusDB / TencentDB for Redis | **red**: data-model/API gap; simple KV → Redis |
| SQS / SNS | CMQ | `tencentcloud-sdk-nodejs` cmq |
| Kinesis | CKafka | Kafka protocol; `kafkajs` / `node-rdkafka` to CKafka endpoints |
| Lambda | SCF | **red**: handler/event model differs |
| SES | Tencent SES | `tencentcloud-sdk-nodejs` ses |
| SMS (via SNS) | Tencent SMS | `tencentcloud-sdk-nodejs` sms |
| RDS/Aurora | TencentDB (CDB) | change connection; SDK `DescribeDBInstances` |
| CloudWatch | Cloud Monitor | `tencentcloud-sdk-nodejs` monitor |
| IAM / STS | CAM / STS | `tencentcloud-sdk-nodejs` cam / sts (temp credentials) |
| EC2 | CVM | `tencentcloud-sdk-nodejs` cvm |
| ELB | CLB | `tencentcloud-sdk-nodejs` clb |
| Route53 | DNSPod | `tencentcloud-sdk-nodejs` dnspod |
| CloudFront | CDN | `tencentcloud-sdk-nodejs` cdn |

Alibaba mapping is isomorphic: OSS→COS, MQ (RocketMQ)→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM, STS→STS.

## GCP source mappings (`gcp-sdk-to-tencent`)

**Dependency switch**: remove `@google-cloud/*` (e.g. `/storage`, `/pubsub`, `/compute`, `/bigquery`, `/firestore`, `/secretmanager`); add Tencent Cloud equivalents as above (COS via `cos-nodejs-sdk-v5`, others via `tencentcloud-sdk-nodejs[-<product>]`).

| GCP | Tencent Cloud | notes |
|---|---|---|
| Cloud Storage (`@google-cloud/storage` `Storage`) | COS (`new COS(...)`) | same COS usage |
| Pub/Sub | CMQ (topic) / CKafka (streaming) | cmq / kafkajs |
| Cloud Functions | SCF | **red**: handler/event rewrite |
| Cloud SQL (MySQL/PG) | TencentDB for MySQL / TDSQL PG | connection/dialect retarget |
| Firestore / Datastore | TcaplusDB / Redis | **red**: data-model gap |
| BigQuery | CDW/TCHouse | **red**: separate migration |
| Memorystore (Redis) | TencentDB for Redis | `ioredis`/`node-redis` unchanged, retarget |
| IAM | CAM | cmq→cam |
| Compute Engine | CVM | cvm |
| Cloud Load Balancing / CDN / DNS | CLB / CDN / DNSPod | clb/cdn/dnspod |
| Secret Manager | SSM | ssm |

## Azure source mappings (`azure-sdk-to-tencent`)

**Dependency switch**: remove `@azure/*` (e.g. `@azure/storage-blob`, `@azure/identity`, `@azure/service-bus`, `@azure/event-hubs`); add Tencent Cloud equivalents.

| Azure | Tencent Cloud | notes |
|---|---|---|
| Blob Storage (`BlobServiceClient`) | COS (`new COS(...)`) | same COS usage |
| Queue Storage / Service Bus | CMQ (queue/topic) / CKafka | cmq / kafkajs |
| Event Hubs | CKafka | kafkajs |
| Azure Functions | SCF | **red**: handler rewrite |
| Azure SQL | TencentDB for SQL Server (same dialect) or TDSQL PG (T-SQL→PL/pgSQL) | dialect decision |
| Azure DB for MySQL/PG | TencentDB for MySQL / TDSQL PG | connection retarget |
| Cosmos DB | TcaplusDB / Redis | **red**: data-model gap |
| Entra ID / AD | CAM | **red**: identity model differs |
| VM / Load Balancer / CDN / DNS | CVM / CLB / CDN / DNSPod | cvm/clb/cdn/dnspod |
| Key Vault | SSM | ssm |

Region mapping: GCP `us-central1`/`europe-west1` → Tencent `ap-guangzhou`/...; Azure `eastus`/`westeurope` → `ap-*`.

## Configuration and credentials

- Region: `ap-guangzhou`/`ap-shanghai`/`ap-beijing`/`ap-nanjing`/`ap-chengdu`/`ap-hongkong`/... (replaces AWS `us-east-1`, Alibaba `cn-hangzhou`, GCP `us-central1`, Azure `eastus`).
- Credentials: env vars `TENCENTCLOUD_SECRET_ID`/`TENCENTCLOUD_SECRET_KEY` (replaces `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY`, `ALIBABACLOUD_ACCESS_KEY_*`, `GOOGLE_APPLICATION_CREDENTIALS`, Azure `DefaultAzureCredential`). Read via `process.env.TENCENTCLOUD_SECRET_ID`.

## Tencent Cloud SDK usage reference (target)

When the recipe requires an SDK swap, emit real Tencent Cloud SDK code per these patterns; do not invent API shapes. For `onprem-to-tencent` data-plane retarget (Kafka/Redis/MySQL/ES), keep the existing client library and only change endpoints/credentials — do not swap to a Tencent SDK.

**COS** (`cos-nodejs-sdk-v5`):
```js
const COS = require('cos-nodejs-sdk-v5');   // ESM: import COS from 'cos-nodejs-sdk-v5'

const cos = new COS({
  SecretId: process.env.TENCENTCLOUD_SECRET_ID,
  SecretKey: process.env.TENCENTCLOUD_SECRET_KEY,
});

// async/await (also supports callback + Promise forms)
await cos.putObject({
  Bucket: 'bucket-1250000000',          // BucketName-APPID
  Region: 'ap-guangzhou',
  Key: 'key',
  Body: fs.createReadStream(path),       // or Buffer / string
});
const data = await cos.getObject({ Bucket: 'bucket-1250000000', Region: 'ap-guangzhou', Key: 'key' });
await cos.deleteObject({ Bucket: 'bucket-1250000000', Region: 'ap-guangzhou', Key: 'key' });
```
For app-side COS, fetch temp credentials via STS (`tencentcloud-sdk-nodejs` sts) and pass `TmpSecretId`/`TmpSecretKey`/`SecurityToken`/`StartTime`/`ExpiredTime` through a `getAuthorization` callback instead of permanent keys.

**Common TC-API products** (`tencentcloud-sdk-nodejs`):
```js
const tencentcloud = require('tencentcloud-sdk-nodejs');
const CvmClient = tencentcloud.cvm.v20170312.Client;

const client = new CvmClient({
  credential: {
    secretId: process.env.TENCENTCLOUD_SECRET_ID,
    secretKey: process.env.TENCENTCLOUD_SECRET_KEY,
  },
  region: 'ap-guangzhou',
  profile: { signMethod: 'TC3-HMAC-SHA256', httpProfile: { reqMethod: 'POST', reqTimeout: 30 } },
});

const resp = await client.DescribeInstances({});
```
With a per-product package: `const { cvm } = require('tencentcloud-sdk-nodejs-cvm'); const CvmClient = cvm.v20170312.Client;`. All products follow this shape: `<product>.v<date>.Client({credential, region, profile})`, endpoint `<product>.tencentcloudapi.com`, typed request/response. Same for `cdb`/`ckafka`/`scf`/`cmq`/`redis`/`ses`/`sms`/`vpc`/`clb`/`cam`/`sts`/`monitor`. (Do not use these server SDKs in a browser — they expose credentials.)

## Database connection (convert SQL alongside `domains/sql.md`)

- Oracle: `oracledb.getConnection({user,password,connectString})` → TDSQL PG `new pg.Pool({host,port,database,user,password})` (or `oracledb` → `pg` driver swap).
- MySQL: `mysql.createConnection({host,user,password,database})` → TencentDB for MySQL, `mysql`/`mysql2` unchanged; only host/creds/region change.
- ORM: Sequelize `dialect: 'oracle'`→`'postgres'` + connection retarget; TypeORM `OracleDriver`→`PostgresDriver`; Prisma `provider = "oracle"`→`"postgresql"` + datasource url; Drizzle pg schema. The model/query call sites stay; only dialect + connection config change.
- Oracle-specific SQL in raw `sequelize.query(...)`/`QueryRunner.query(...)`/Prisma `$queryRaw` converts per `domains/sql.md`.

## onprem-to-tencent (self-hosted → Tencent managed)

For `onprem-to-tencent`, the data-plane client library usually stays the same — only endpoint/credentials/region retarget. Swap to a Tencent SDK only for COS and control-plane.

| Self-hosted | Tencent managed | client lib | change |
|---|---|---|---|
| self-hosted MySQL/PG | TencentDB for MySQL / TDSQL PG | `mysql`/`mysql2`/`pg` unchanged | connection params/region |
| self-hosted Kafka | CKafka | `kafkajs` / `node-rdkafka` unchanged | bootstrap endpoints + SASL |
| self-hosted Redis | TencentDB for Redis | `ioredis` / `node-redis` unchanged | host/port/creds |
| self-hosted ES | Tencent Cloud ES | `@elastic/elasticsearch` unchanged | endpoint |
| self-hosted RabbitMQ | TDMQ for RabbitMQ | `amqplib` unchanged | host/vhost/user/password |
| self-hosted MongoDB | TencentDB for MongoDB | `mongodb` unchanged | connection string retarget |
| self-hosted object store | COS | switch to `cos-nodejs-sdk-v5` | SDK swap + bucket/region |
| MinIO / S3-compatible store | COS | switch `minio` → `cos-nodejs-sdk-v5` | SDK swap + bucket/region |
| self-hosted Memcached | TencentDB for Redis | switch `memcached`/`memjs` → `ioredis` | cache API swap |
| Bull/BullMQ (Redis) | TencentDB for Redis | unchanged | `redis` connection retarget |
| Prometheus remote write | TMP | config-level | remote write endpoint |

Connection retarget goes in `build_changes` on files that EXIST in the source tree, or as a `green` item on the source file that holds the literal — never on an invented config file.
**Retargeting rule**: never keep a self-hosted host as a fallback default (`const host = process.env.DB_HOST || 'localhost'`) — the gate fails on any literal self-hosted endpoint. Use a placeholder (`<tencentdb-host>`) or require the env var (`process.env.DB_HOST` with no fallback).
**Inline-literal rule**: if endpoints/credentials are hardcoded inline (e.g. `new pg.Pool({host:'127.0.0.1',...})`, `new Redis('localhost:6379')`, `new Kafka({brokers:['localhost:9092']})`), edit that inline literal in place to the Tencent managed-service endpoint + auth; emit a `green` item on THAT file. Do NOT mark it `blue`/"keep verbatim" and do NOT invent a new `config.js`/`.env` that doesn't exist in source.

## Embedded SQL scan locations (convert per `domains/sql.md`)

Scan and convert in the application scope (`obj_type: "embedded"`): `sequelize.query(...)` raw strings, TypeORM `queryRunner.query(...)`, Knex `knex.raw(...)`, Prisma `$queryRaw`/`$executeRaw`, plain `pg.Client.query(...)`/`mysql.query(...)` strings. Under TDSQL PG Oracle-compatibility mode keep Oracle SQL verbatim (blue); under PostgreSQL mode apply `domains/sql.md` mappings. Red items are preserved with `// tmb-uncertain: <reason>`.

## Language-version upgrade (`lang-modernize`, only when CHANGE_SPEC includes it)

Node.js / TypeScript upgrade (bump `engines.node` / `package.json`; TS `target`/`lib`): callbacks → `async`/`await`; `var`→`const`/`let`; CommonJS `require`→ESM `import` where the package type allows; default Node 14/16 → 20 (LTS); TypeScript: enable `strict`, replace `any` with concrete types, use optional chaining `?.` / nullish coalescing `??`, template literals, `Array`/`Object` typed generics, discriminated unions; drop deprecated `request`/`node-uuid`/`mkdirp` for stdlib (`fetch`, `crypto.randomUUID()`, `fs.promises.mkdir`). Watch for ESM/CJS interop and for removed Node APIs.

## Red-flag items (manual)

SCF handler/trigger rewrite, DynamoDB/Cosmos DB→TcaplusDB data-model gap, IAM/Entra ID policy semantic differences, Oracle-specific SQL in raw query strings, features with no Tencent Node SDK (fall back to a thin HTTP API wrapper), GCP/Azure features with no Tencent equivalent. On-prem: RabbitMQ plugins/management-API unsupported by TDMQ; NFS POSIX semantics on COS/CFS; custom Prometheus exporters.

## Verification

- Build: `npm ci && npm run build` (or `tsc --noEmit` for TS); syntax `node --check` / `node -c`; tests `npm test`.
- Self-heal: feed compile/runtime errors back; **never revert to the old SDK** to clear an error — find the correct Tencent Cloud SDK usage instead.