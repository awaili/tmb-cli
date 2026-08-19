"""Local codebase inventory: file walking, language detection, manifests, markers.

The factual layer fed to the LLM. Stdlib only."""
import os, re, json
from pathlib import Path

EXT_LANG = {
    ".java": "java", ".kt": "java", ".kts": "java",
    ".scala": "java", ".sc": "java",
    ".py": "python",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "javascript", ".tsx": "javascript",
    ".cs": "csharp", ".csx": "csharp",
    ".php": "php",
    ".rb": "ruby",
    ".go": "go",
    ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".c": "cpp",
    ".h": "cpp", ".hpp": "cpp", ".hh": "cpp",
    ".sql": "sql", ".pks": "sql", ".pkb": "sql", ".trg": "sql",
    ".vw": "sql", ".func": "sql",
}

SKIP_DIRS = {".git", ".tmb", "node_modules", "dist", "build", "target", "vendor",
             "__pycache__", ".venv", "venv", ".idea", ".vscode", ".next", "coverage",
             "out", ".gradle", "cmake-build-debug"}
SKIP_FILES = {".ds_store", "package-lock.json", "go.sum", "yarn.lock", "pnpm-lock.yaml"}
SKIP_SUFFIXES = (".min.js", ".min.css", ".pyc", ".class", ".o", ".so", ".a", ".exe")

MANIFEST_NAMES = {"pom.xml", "build.gradle", "build.gradle.kts", "package.json",
                  "requirements.txt", "pyproject.toml", "setup.py", "cmakelists.txt",
                  "meson.build", "conanfile.txt", "go.mod", "cargo.toml",
                  "composer.json", "gemfile", "gemfile.lock", "packages.config",
                  "dockerfile", "docker-compose.yml", "docker-compose.yaml",
                  "docker-compose.dev.yml", "containerfile"}

# marker patterns -> category label
MARKERS = [
    ("AWS SDK", re.compile(r"\bboto3\b|\bbotocore\b|com\.amazonaws|software\.amazon\.awssdk|\baws-cpp-sdk\b|\bAws::|#include\s*<aws/|@aws-sdk/|require\(['\"]aws-sdk|from\s+['\"]aws-sdk|\bAWSSDK\.|aws/aws-sdk-php|Aws::S3::|Aws\\S3")),
    ("Alibaba SDK", re.compile(r"\boss2\b|com\.aliyun|aliyun[-_]python[-_]sdk|aliyun-java-sdk|ali-oss|aliyuncs/oss-sdk-php|Aliyun\.OSS|Aliyun::OSS|@alicloud/|OssClient")),
    ("GCP SDK", re.compile(r"com\.google\.cloud|google\.cloud|google-cloud-|\bgoogle::cloud\b|@google-cloud/|Google\.Cloud\.|google/cloud-|Google::Cloud|Google\\Cloud")),
    ("Azure SDK", re.compile(r"com\.azure|azure\.storage|azure\.identity|azure-mgmt-|com\.microsoft\.azure|\bazure::|@azure/|Azure\.Storage|MicrosoftAzure.Storage|azure-storage-blob|Azure::Storage")),
    ("Oracle DB driver", re.compile(r"oracle\.jdbc|\bojdbc\b|\bcx_Oracle\b|\boracledb\b|jdbc:oracle:|Oracle\.ManagedDataAccess|OracleConnection|oci_connect|ruby-oci8|\bOCI8\b")),
    ("MySQL driver", re.compile(r"mysql-connector|com\.mysql|\bMySQLdb\b|mysql\.connector|mysql\+|jdbc:mysql:|MySqlConnector|MySql\.Data|\bmysql2\b|mysqli_connect")),
    ("Kafka", re.compile(r"\bkafka-python\b|kafka-clients|librdkafka|KafkaProducer|KafkaConsumer|bootstrap_servers")),
    ("Redis", re.compile(r"\bredis\.Redis\b|import redis|\bJedis\b|\blettuce\b|RedisClient\b|redis-py")),
    ("Oracle PL/SQL", re.compile(r"\bDBMS_OUTPUT\b|\bUTL_FILE\b|\bUTL_HTTP\b|\bPACKAGE\b|\bSYSDATE\b|\bNVL\s*\(|\bROWNUM\b|PRAGMA\s+AUTONOMOUS")),
    ("SQL Server T-SQL", re.compile(r"\bGETDATE\s*\(|\bISNULL\s*\(|\b@@IDENTITY\b|@\w+\s+(INT|VARCHAR|BIT|NVARCHAR)|\bSCOPE_IDENTITY\b|SET\s+NOCOUNT")),
    ("MySQL dialect", re.compile(r"\bDELIMITER\b|\bIFNULL\s*\(|\bGROUP_CONCAT\b|\bAUTO_INCREMENT\b|`[a-z_]+`")),
    ("Java legacy", re.compile(r"javax\.[a-z]+|<source>8</source>|java\.version[=: ]*8|new\s+Integer\s*\(|BigDecimal\.ROUND_")),
    ("Python 2", re.compile(r"\bxrange\b|\biteritems\b|\bhas_key\b|\bunicode\s*\(|except\s+\w+\s*,\s*\w|print\s+['\"]")),
    ("C++ legacy", re.compile(r"std::auto_ptr|\bNULL\b|std::printf|typedef\s+\w+\s+\*|boost::shared_ptr|<stdio\.h>")),
    ("AWS SDK for Go", re.compile(r"github\.com/aws/aws-sdk-go(?:-v2)?|github\.com/aws/aws-sdk-go-v2")),
    ("Alibaba SDK for Go", re.compile(r"github\.com/aliyun/aliyun-oss-go-sdk|github\.com/aliyun/aliyun-(?:cloudapi-|go-sdk)")),
    ("GCP SDK for Go", re.compile(r"cloud\.google\.com/go")),
    ("Azure SDK for Go", re.compile(r"github\.com/Azure/azure-sdk-for-go")),
    ("Go legacy", re.compile(r"\bioutil\b|\brand\.Seed\b|golang\.org/x/net/context|\binterface\{\}")),
    ("Scala 2.12 legacy", re.compile(r"scala\.collection\.JavaConverters")),
    ("SQL cursor loop (modernization candidate)", re.compile(r"FOR\s+\w+\s+IN\s+SELECT", re.I)),
    ("RabbitMQ", re.compile(r"\bpika\b|amqplib|spring-amqp|rabbitmq\.client|RabbitTemplate|rabbitmq-c")),
    ("MongoDB", re.compile(r"\bpymongo\b|mongodb-driver|mongocxx|MongoClient|mongodb://")),
    ("Memcached", re.compile(r"\bpymemcache\b|python-memcached|spymemcached|XMemcached|memcache")),
    ("MinIO / S3-compatible store", re.compile(r"\bminio\b|MinioClient|minio-py")),
    ("Elasticsearch client", re.compile(r"\belasticsearch\b|RestHighLevelClient|elasticsearch-py|Elasticsearch\(")),
    ("Celery", re.compile(r"\bcelery\b|from celery import|Celery\(")),
    ("Solr", re.compile(r"\bsolrpy\b|\bsolrj\b|SolrClient|solr\.core")),
    ("ClickHouse", re.compile(r"clickhouse-driver|clickhouse-jdbc|clickhouse-cpp|clickhouse-client")),
    ("Containerfile / Dockerfile", re.compile(r"^FROM\s+\S|\bDockerfile\b|\bcontainerfile\b", re.M)),
    ("Kubernetes manifest", re.compile(
        r"kind:\s*(Deployment|Service|ConfigMap|Secret|Ingress|StatefulSet|DaemonSet|Job|CronJob|HorizontalPodAutoscaler)\b", re.I)),
]

# config / embedded-SQL-bearing files scanned in addition to code files
CONFIG_EXTS = (".xml", ".yml", ".yaml", ".properties", ".env", ".conf", ".ini", ".toml")

MAX_MANIFEST_BYTES = 2000
MAX_FILES_PER_LANG = 400
MAX_MARKER_HITS_PER_CAT = 6


def _skip(path, name):
    if name.lower() in SKIP_FILES:
        return True
    if name.lower().endswith(SKIP_SUFFIXES):
        return True
    return False


def walk(path):
    """Yield (abspath, relpath, lang) for code files under path."""
    path = Path(path).resolve()
    for dp, dn, fn in os.walk(path):
        dn[:] = [d for d in dn if d not in SKIP_DIRS and not d.startswith(".")
                 and d != "node_modules"]
        for f in fn:
            if _skip(dp, f):
                continue
            ext = os.path.splitext(f)[1].lower()
            lang = EXT_LANG.get(ext)
            if not lang:
                continue
            ap = os.path.join(dp, f)
            rp = os.path.relpath(ap, path)
            yield ap, rp, lang


def _scan_manifests(path):
    """Walk the tree (respecting skip dirs) and capture manifest + config files
    by name, regardless of code extension. Returns {relpath: text}."""
    path = Path(path).resolve()
    out = {}
    for dp, dn, fn in os.walk(path):
        dn[:] = [d for d in dn if d not in SKIP_DIRS and not d.startswith(".")]
        for f in fn:
            low = f.lower()
            if (low in MANIFEST_NAMES or low in (".env",)
                    or low.endswith((".yml", ".yaml", ".properties",
                                     ".csproj", ".fsproj", ".vbproj", ".props", ".targets"))):
                ap = os.path.join(dp, f)
                rp = os.path.relpath(ap, path)
                try:
                    out[rp] = open(ap, encoding="utf-8", errors="ignore").read(MAX_MANIFEST_BYTES)
                except Exception:
                    pass
    return out


def _iter_config(path):
    """Yield (abspath, relpath) for config/embedded-SQL files (xml/yml/properties/env),
    excluding manifests (handled separately) and skip dirs."""
    path = Path(path).resolve()
    for dp, dn, fn in os.walk(path):
        dn[:] = [d for d in dn if d not in SKIP_DIRS and not d.startswith(".")]
        for f in fn:
            low = f.lower()
            if low in MANIFEST_NAMES:
                continue
            if not low.endswith(CONFIG_EXTS):
                continue
            ap = os.path.join(dp, f)
            rp = os.path.relpath(ap, path)
            yield ap, rp


def scan(path):
    """Return {inventory, manifests, markers, file_list}."""
    path = Path(path).resolve()
    lang_files = {}  # lang -> [relpath]
    lang_loc = {}
    manifests = _scan_manifests(path)
    file_list = []
    marker_hits = {label: [] for label, _ in MARKERS}

    files_scanned = 0
    for ap, rp, lang in walk(path):
        file_list.append({"path": rp, "language": lang, "obj_type": "file"})
        lang_files.setdefault(lang, []).append(rp)
        try:
            loc = sum(1 for _ in open(ap, encoding="utf-8", errors="ignore"))
        except Exception:
            loc = 0
        lang_loc[lang] = lang_loc.get(lang, 0) + loc
        # marker scan (cap per category)
        if files_scanned < MAX_FILES_PER_LANG * 4:
            try:
                txt = open(ap, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            for label, rx in MARKERS:
                if len(marker_hits[label]) >= MAX_MARKER_HITS_PER_CAT:
                    continue
                for m in rx.finditer(txt):
                    ln = txt.count("\n", 0, m.start()) + 1
                    snippet = txt[m.start():m.start() + 60].replace("\n", " ").strip()
                    marker_hits[label].append(f"{rp}:{ln}: {snippet}")
                    if len(marker_hits[label]) >= MAX_MARKER_HITS_PER_CAT:
                        break
        files_scanned += 1

    # config / embedded-SQL files (xml/yml/properties): scan for markers + list them
    for ap, rp in _iter_config(path):
        file_list.append({"path": rp, "language": "config", "obj_type": "embedded"})
        try:
            txt = open(ap, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        for label, rx in MARKERS:
            if len(marker_hits[label]) >= MAX_MARKER_HITS_PER_CAT:
                continue
            for m in rx.finditer(txt):
                ln = txt.count("\n", 0, m.start()) + 1
                snippet = txt[m.start():m.start() + 60].replace("\n", " ").strip()
                marker_hits[label].append(f"{rp}:{ln}: {snippet}")
                if len(marker_hits[label]) >= MAX_MARKER_HITS_PER_CAT:
                    break

    # manifests (CMakeLists.txt / pom.xml / requirements.txt / ...): scan for markers too
    for rp, txt in manifests.items():
        for label, rx in MARKERS:
            if len(marker_hits[label]) >= MAX_MARKER_HITS_PER_CAT:
                continue
            for m in rx.finditer(txt):
                ln = txt.count("\n", 0, m.start()) + 1
                snippet = txt[m.start():m.start() + 60].replace("\n", " ").strip()
                marker_hits[label].append(f"{rp}:{ln}: {snippet}")
                if len(marker_hits[label]) >= MAX_MARKER_HITS_PER_CAT:
                    break

    inventory = {
        "path": str(path),
        "languages": {l: {"files": len(fs), "loc": lang_loc.get(l, 0)}
                      for l, fs in lang_files.items()},
        "total_files": sum(len(fs) for fs in lang_files.values()),
        "total_loc": sum(lang_loc.values()),
    }

    markers_txt = []
    for label, hits in marker_hits.items():
        if hits:
            markers_txt.append(f"### {label} ({len(hits)}+)")
            for h in hits[:6]:
                markers_txt.append(f"  - {h}")
    markers = "\n".join(markers_txt) if markers_txt else "(none detected)"

    manifests_txt = []
    for rp, txt in manifests.items():
        manifests_txt.append(f"--- {rp} ---\n{txt}\n")
    manifests_block = "\n".join(manifests_txt) if manifests_txt else "(no manifests)"

    return {
        "inventory": inventory,
        "manifests": manifests_block,
        "markers": markers,
        "file_list": file_list,
    }


def file_list_for_plan(path, skill):
    """Candidate file/object list for the plan phase, filtered to the skill's languages.
    Code skills also include config/embedded-SQL files (xml/yml/properties/env) so the
    plan can itemize embedded SQL (e.g. MyBatis mapper XML) and connection config."""
    langs = set(skill["fm"].get("languages", []) or [])
    is_code = bool(langs & {"java", "python", "cpp", "go", "javascript", "csharp", "php", "ruby"})
    out = []
    for ap, rp, lang in walk(path):
        if langs and lang not in langs:
            continue
        out.append({"path": rp, "language": lang, "obj_type": "file",
                    "lines": _loc(ap), "dialect": "sql" if lang == "sql" else ""})
    if is_code:
        for ap, rp in _iter_config(path):
            out.append({"path": rp, "language": "config", "obj_type": "embedded",
                        "lines": _loc(ap), "dialect": ""})
    return out


def _loc(ap):
    try:
        return sum(1 for _ in open(ap, encoding="utf-8", errors="ignore"))
    except Exception:
        return 0