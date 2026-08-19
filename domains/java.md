# Domain guide — Java (migrate onto Tencent Cloud)

> Injected into `{{DOMAIN_GUIDE}}`. Covers `aws-sdk-to-tencent` / `aliyun-sdk-to-tencent` / `gcp-sdk-to-tencent` / `azure-sdk-to-tencent` / `onprem-to-tencent` / `lang-modernize`.

> **JVM languages (Kotlin / Scala).** Kotlin (`.kt`/`.kts`) and Scala (`.scala`/`.sc`) compile to JVM bytecode and consume the **same** Tencent Cloud SDK Java artifacts and the **same** AWS/Alibaba/GCP/Azure Java SDK imports as Java — the dependency switch, source→target call mapping, COS + TC-API SDK usage reference, DB driver swap, and on-prem table below all apply verbatim (the Java `import` paths are valid Kotlin/Scala). Language-specific modernization is in the "Language-version upgrade" section.

## Target

Java application: switch cloud-service calls from AWS/Alibaba SDKs to **Tencent Cloud SDKs**, retarget the database to **TencentDB**. Behavior preserved; only infrastructure calls and connection config change.

## Dependency switch (pom.xml / build.gradle → plan `build_changes`)

**Remove:**
- `com.amazonaws:aws-java-sdk-*`, `software.amazon.awssdk:*`
- `com.aliyun:aliyun-sdk-*`, `com.aliyun.oss:aliyun-sdk-oss`, `com.aliyun:aliyun-java-sdk-*`

**Add** (only products actually used):
- Common TC-API products: `com.tencentcloudapi:tencentcloud-sdk-java-<product>` — e.g. `cvm`/`cdb`/`ckafka`/`scf`/`cmq`/`redis`/`ses`/`sms`/`vpc`/`cdn`/`clb`/`cam`/`sts`/`monitor`. Namespace `com.tencentcloudapi.api.<product>.<version>`.
- **COS (object storage) is separate**: `com.qcloud:cos_api`, namespace `com.qcloud.cos.*` (not part of tencentcloud-sdk-java).
- DB driver: Oracle `ojdbc*` / `com.oracle.database.jdbc:ojdbc*` → TDSQL PG `org.postgresql:postgresql` or the Tencent TDSQL PG Connector; MySQL → TencentDB for MySQL driver unchanged (`mysql-connector-j`).

## Cloud-service call mapping (AWS → Tencent Cloud)

| AWS | Tencent Cloud | SDK / notes |
|---|---|---|
| S3 (`AmazonS3`) | COS (`COSClient`) | `com.qcloud.cos.COSClient`; `putObject/getObject/listObjects/deleteObject/createBucket`; region `ap-xxx`; `COSCredentialsProvider` (temp credentials recommended) |
| DynamoDB | TcaplusDB / TencentDB for Redis | **red**: large data-model/API gap, needs manual review; simple KV → Redis |
| SQS | CMQ (queue) | `tencentcloudapi.cmq` |
| SNS | CMQ (topic) | `tencentcloudapi.cmq` |
| Kinesis | CKafka | Kafka protocol; connect `kafka-clients` to CKafka endpoints |
| Lambda | SCF | **red**: handler signature and trigger model differ; code-level rewrite |
| SES | Tencent SES | `tencentcloudapi.ses` |
| SMS (via SNS) | Tencent SMS | `tencentcloudapi.sms` |
| RDS/Aurora | TencentDB (CDB) | change connection strings; SDK `DescribeDBInstances` etc. |
| CloudWatch | Cloud Monitor | `tencentcloudapi.monitor` |
| IAM / STS | CAM / STS | `tencentcloudapi.cam`, `tencentcloudapi.sts` (temp credentials) |
| EC2 | CVM | `tencentcloudapi.cvm` |
| ELB | CLB | `tencentcloudapi.clb` |
| VPC | VPC | `tencentcloudapi.vpc` |
| Route53 | DNSPod | `tencentcloudapi.dnspod` |
| CloudFront | CDN | `tencentcloudapi.cdn` |

Alibaba mapping is isomorphic: OSS→COS, MQ (RocketMQ)→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM, STS→STS.

## GCP source mappings (`gcp-sdk-to-tencent`)

**Dependency switch**: remove `com.google.cloud:google-cloud-*` (e.g. `-storage`, `-pubsub`, `-compute`, `-bigquery`, `-firestore`, `-secretmanager`); add Tencent Cloud equivalents as above (COS via `com.qcloud:cos_api`, others via `com.tencentcloudapi:tencentcloud-sdk-java-<product>`).

| GCP | Tencent Cloud | notes |
|---|---|---|
| Cloud Storage (`com.google.cloud.storage.Storage`) | COS (`COSClient`) | same COSClient usage as the AWS path |
| Pub/Sub | CMQ (topic) / CKafka (streaming) | `tencentcloudapi.cmq` / `kafka-clients` |
| Cloud Functions | SCF | **red**: handler/event rewrite |
| Cloud SQL (MySQL/PG) | TencentDB for MySQL / TDSQL PG | JDBC URL/driver retarget |
| Firestore / Datastore | TcaplusDB / Redis | **red**: data-model gap |
| BigQuery | Tencent Cloud Warehouse (CDW/TCHouse) | **red**: separate migration |
| Spanner | TDSQL | **red**: data-model |
| Memorystore (Redis) | TencentDB for Redis | client unchanged, retarget |
| IAM | CAM | `tencentcloudapi.cam` |
| Compute Engine | CVM | `tencentcloudapi.cvm` |
| Cloud Load Balancing | CLB | `tencentcloudapi.clb` |
| Cloud CDN | CDN | `tencentcloudapi.cdn` |
| Cloud DNS | DNSPod | `tencentcloudapi.dnspod` |
| Cloud Monitoring | Cloud Monitor | `tencentcloudapi.monitor` |
| Secret Manager | SSM (Secrets Manager) | `tencentcloudapi.ssm` |
| KMS | KMS | `tencentcloudapi.kms` |
| GKE | TKE | control-plane only |
| Cloud Run | SCF / Tencent Cloud Run | container workloads |

## Azure source mappings (`azure-sdk-to-tencent`)

**Dependency switch**: remove `com.azure:azure-*` and `com.microsoft.azure:*` (e.g. `azure-storage-blob`, `azure-mgmt-compute`, `azure-identity`); add Tencent Cloud equivalents.

| Azure | Tencent Cloud | notes |
|---|---|---|
| Blob Storage (`com.azure.storage.blob.BlobServiceClient`) | COS (`COSClient`) | same COSClient usage |
| Queue Storage | CMQ (queue) | `tencentcloudapi.cmq` |
| Service Bus | CMQ (queue/topic) / CKafka | `tencentcloudapi.cmq` / `kafka-clients` |
| Event Hubs | CKafka | `kafka-clients` |
| Event Grid | CMQ / SCF triggers | |
| Azure Functions | SCF | **red**: handler rewrite |
| Azure SQL | TencentDB for SQL Server (same dialect) or TDSQL PG (with T-SQL→PL/pgSQL) | dialect decision |
| Azure DB for MySQL/PG | TencentDB for MySQL / TDSQL PG | connection retarget |
| Cosmos DB | TcaplusDB / Redis | **red**: data-model gap |
| Redis Cache | TencentDB for Redis | client unchanged, retarget |
| Entra ID / AD | CAM | **red**: identity model differs |
| VM | CVM | `tencentcloudapi.cvm` |
| Load Balancer | CLB | `tencentcloudapi.clb` |
| CDN | CDN | `tencentcloudapi.cdn` |
| Azure DNS | DNSPod | `tencentcloudapi.dnspod` |
| Azure Monitor | Cloud Monitor | `tencentcloudapi.monitor` |
| Key Vault | SSM (Secrets Manager) | `tencentcloudapi.ssm` |
| AKS | TKE | control-plane only |

Region mapping: GCP `us-central1`/`europe-west1` → Tencent `ap-guangzhou`/...; Azure `eastus`/`westeurope` → `ap-*`.

## Configuration and credentials

- Region: `ap-guangzhou`/`ap-shanghai`/`ap-beijing`/`ap-nanjing`/`ap-chengdu`/`ap-hongkong`/... (replaces AWS `us-east-1` etc., Alibaba `cn-hangzhou` etc.).
- Credentials: `AccessKey`/`SecretKey` → `SecretId`/`SecretKey`; env vars `TENCENTCLOUD_SECRET_ID`/`TENCENTCLOUD_SECRET_KEY`; profile → Tencent Cloud Credential.

## Tencent Cloud SDK usage reference (target)

When the recipe requires an SDK swap (`aws-sdk-to-tencent` / `aliyun-sdk-to-tencent`, or COS / control-plane under `onprem-to-tencent`), emit real Tencent Cloud SDK code per these patterns; do not invent API shapes. For `onprem-to-tencent` data-plane retarget (Kafka/Redis/MySQL/ES), keep the existing client library and only change endpoints/credentials — do not swap to a Tencent SDK.

**COS** (`com.qcloud:cos_api`, namespace `com.qcloud.cos.*`):
```java
import com.qcloud.cos.COSClient;
import com.qcloud.cos.ClientConfig;
import com.qcloud.cos.auth.BasicCOSCredentials;   // or BasicSessionCredentials for STS temp creds
import com.qcloud.cos.region.Region;
import com.qcloud.cos.model.PutObjectRequest;
import com.qcloud.cos.model.GetObjectRequest;

var cred = new BasicCOSCredentials(secretId, secretKey);
var cos = new COSClient(cred, new ClientConfig(new Region("ap-guangzhou")));
cos.putObject(new PutObjectRequest("bucket-1250000000", "key", file));
cos.getObject(new GetObjectRequest("bucket-1250000000", "key"), localFile);
cos.deleteObject("bucket-1250000000", "key");
```
For app-side COS, fetch temp credentials via STS (`tencentcloudapi.sts`) and use `BasicSessionCredentials(id, key, token)`.

**Common TC-API products** (`com.tencentcloudapi:tencentcloud-sdk-java-<product>`, namespace `com.tencentcloudapi.api.<product>.<version>`):
```java
import com.tencentcloudapi.common.Credential;
import com.tencentcloudapi.common.ClientProfile;
import com.tencentcloudapi.common.HttpProfile;
import com.tencentcloudapi.cvm.v20170312.CvmClient;
import com.tencentcloudapi.cvm.v20170312.models.*;

Credential cred = new Credential(secretId, secretKey);
HttpProfile http = new HttpProfile(); http.setEndpoint("cvm.tencentcloudapi.com");
ClientProfile profile = new ClientProfile(); profile.setHttpProfile(http);
CvmClient client = new CvmClient(cred, "ap-guangzhou", profile);
DescribeInstancesResponse resp = client.DescribeInstances(new DescribeInstancesRequest());
```
All common TC-API products follow this shape: `<Product>Client(cred, region, profile)`, endpoint `<product>.tencentcloudapi.com`, typed `Request`/`Response` models. Same pattern for `cdb`/`ckafka`/`scf`/`cmq`/`redis`/`ses`/`sms`/`vpc`/`clb`/`cam`/`sts`/`monitor`.

## Database connection (convert SQL alongside `domains/sql.md`)

- Oracle: `jdbc:oracle:thin:@host:1521:sid` / `oracle.jdbc.OracleDriver` → TDSQL PG `jdbc:postgresql://host:port/db` / `org.postgresql.Driver`.
- Hibernate dialect: `org.hibernate.dialect.OracleDialect` → `PostgreSQLDialect` (TDSQL PG Oracle-compat may use a compatible dialect).
- Oracle-specific SQL/functions in MyBatis XML convert per `domains/sql.md`; red items are flagged in sync.

## onprem-to-tencent (self-hosted → Tencent managed)

For `onprem-to-tencent`, the data-plane client library usually stays the same — only endpoint/credentials/region retarget to the Tencent managed service. Switch to a Tencent SDK only for control-plane (create/manage resources), which applications rarely do.

| Self-hosted | Tencent managed | client lib | change |
|---|---|---|---|
| self-hosted MySQL/PG | TencentDB for MySQL / TDSQL PG | JDBC unchanged | connection URL/creds/region |
| self-hosted Kafka | CKafka | `kafka-clients` unchanged | bootstrap endpoints + SASL |
| self-hosted Redis | TencentDB for Redis | jedis/lettuce unchanged | host/port/creds |
| self-hosted Redis sentinel/cluster | TencentDB for Redis | jedis/lettuce unchanged | drop sentinel/cluster discovery → single host:port |
| self-hosted ES | Tencent Cloud ES | ES Java client unchanged | endpoint |
| self-hosted RabbitMQ | TDMQ for RabbitMQ | spring-amqp / `rabbitmq-java-client` unchanged | host/vhost/user/password |
| self-hosted MongoDB | TencentDB for MongoDB | `mongodb-driver` unchanged | connection string retarget |
| self-hosted Memcached | TencentDB for Redis | switch spymemcached → jedis/lettuce | cache API swap (set/get/delete) |
| self-hosted Solr | Tencent Cloud ES | switch solrj → ES Java client | SDK swap + index mapping |
| self-hosted ClickHouse | TencentCloud ClickHouse | clickhouse-jdbc unchanged | host/port/creds |
| self-hosted object store | COS | switch to `com.qcloud:cos_api` | SDK swap + bucket/region |
| MinIO / S3-compatible store | COS | switch minio-java → `com.qcloud:cos_api` | SDK swap + bucket/region |
| NFS mount / local disk file store | COS / CFS | switch file IO → `com.qcloud:cos_api` | SDK swap; small hot files keep local + note CFS |
| ZooKeeper/Consul/Nacos registry | TSE / keep on TKE | curator/consul/nacos clients unchanged | registry endpoint retarget |
| log pipeline (Logstash/Kibana) | CLS / Tencent Cloud ES | config-level | shipper output → CLS |
| Prometheus/Grafana | TMP + Grafana | config-level | remote write endpoint → TMP |
| self-hosted SMS / mail relay | SMS / SES | switch gateway client → `tencentcloudapi.sms/ses` | SDK swap |
| cron/Quartz scheduler | SCF timer / TKE CronJob | code unchanged | multi-replica: ShedLock/leader election or TKE CronJob, else replicas:1 (see container.md stateless) |

Connection retarget goes in `build_changes` on files that EXIST in the source tree, or as a `green` item on the source file that holds the literal — never on an invented config file.
**Retargeting rule**: when replacing a self-hosted host, never keep it as a fallback default (`String host = System.getenv().getOrDefault("DB_HOST", "localhost")`) — the migration gate fails on any literal self-hosted endpoint. Use a placeholder (`<tencentdb-host>`) or require the env var.
**Inline-literal rule (important)**: if the endpoint/credentials are hardcoded inline in a source file (e.g. `p.put("bootstrap.servers", "localhost:9092")`, `jdbc:oracle:...@127.0.0.1:1521`, `new Jedis("localhost")`), you MUST edit that inline literal in place to the Tencent managed-service endpoint + auth (CKafka VPC endpoint + `security.protocol`/`sasl.mechanism`/jaas; `<tencentdb-host>` URL; Redis host:port). Emit a `green` item on THAT source file with the inline edit — do NOT mark the file `blue`/"keep verbatim", and do NOT invent a new `application.yml`/`.env`/`kafka.properties` that doesn't exist in source (the engine drops `build_changes` for non-existent files, so such a retarget silently never happens). `blue`/"keep verbatim" applies only to files with no inline self-hosted endpoint/credential literal.

## Embedded SQL scan locations (convert per `domains/sql.md`)

Scan and convert these in the application scope (`obj_type: "embedded"`): MyBatis mapper XML (`<select>`/`<update>` bodies), JPA/Hibernate native queries (`@Query(nativeQuery=true)`, `createNativeQuery`), HQL (verify against the TDSQL PG dialect), raw JDBC strings (`Statement`/`PreparedStatement`), Spring `JdbcTemplate` query strings. Under TDSQL PG Oracle-compatibility mode prefer keeping Oracle SQL verbatim (blue); under PostgreSQL mode apply `domains/sql.md` Section B mappings to each statement. Red items are preserved with `// tmb-uncertain: <reason>`.

## Language-version upgrade (`lang-modernize`, only when CHANGE_SPEC includes it)

Java 8/11 → 17/21: `javax.*`→`jakarta.*` (Spring Boot 3 / Jakarta EE 9+), `new Integer()`→`Integer.valueOf()`, `BigDecimal.ROUND_*`→`RoundingMode`, `sun.misc.BASE64Encoder`→`java.util.Base64`, `Mockito.Matchers`→`ArgumentMatchers`, JUnit4→5 (`@Before`→`@BeforeEach`, `Assert`→`Assertions`, `@RunWith`→`@ExtendWith`), add text blocks / `var` / enhanced `switch` / `record` (DTOs).

**Kotlin** (`.kt`/`.kts`, bump `kotlin.jvm.target`/`kotlin-gradle-plugin`): Kotlin 1.x → 1.9/2.x — `kotlinx.coroutines` `experimental`→stable APIs, `kotlin.Pair`/`Triple`→data class where clearer, `lateinit` review, `@JvmStatic`/`@JvmField` only where Java interop needs it, adopt `data class`/`sealed`/`when` exhaustiveness, `Result`, K2 compiler migration (2.x). The cloud SDK imports stay Java (`com.qcloud.cos.*`, `com.tencentcloudapi.*`) — only idioms change. Watch for K2 stricter rules and removed `kotlin.synthetic`.

**Scala** (`.scala`/`.sc`, bump `scalaVersion` in `build.sbt`/`build.sc`): Scala 2.12 → 2.13 / 3.x — `scala.collection.JavaConverters`→`scala.jdk.CollectionConverters` (2.13, the marker scan flags the old import); `scala.collection.mutable`/immutable collection redesign; `Future`/`ExecutionContext` unchanged; Scala 3 syntax (`given`/`using`/`extension`/`enum`/`opaque type`, top-level defs, indentation-based) is a larger migration — flag as **red** when the codebase uses macros/implicit search that break under Scala 3. The cloud SDK imports stay Java.

## Red-flag items (manual)

SCF handler rewrite, DynamoDB→TcaplusDB data-model gap, IAM policy semantic differences, Oracle-specific SQL in MyBatis XML, AWS/Alibaba features with no Tencent Cloud equivalent. On-prem: RabbitMQ plugins/management-API usage unsupported by TDMQ; MongoDB replica-set manual ops/oplog tooling; NFS POSIX lock/symlink semantics on COS/CFS; custom Prometheus exporters; ZooKeeper leadership/ordering guarantees; POSIX file IO that must stay synchronous on local disk.

## Verification

- Build: `mvn -q compile` / `gradle build`; tests `mvn test`. Kotlin: `gradle kotlinBuild`/`./gradlew compileKotlin` (or `mvn` with kotlin-maven-plugin). Scala: `sbt compile` / `mill __.compile`.
- Self-heal: feed compile errors back; **never revert to the old SDK** to clear an error — find the correct Tencent Cloud SDK usage instead.