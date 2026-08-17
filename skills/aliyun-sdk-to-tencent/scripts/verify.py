#!/usr/bin/env python3
"""Hard gate: scan migrated code for residual source-SDK references (aliyun-sdk-to-tencent).

Target: zero hits (excluding .tmb/backup and .git). Any residual = incomplete migration.
"""
import os, sys, re

PATTERNS = [
    r"\bboto3\b", r"\bbotocore\b", r"\boss2\b", r"aliyun[-_]python[-_]sdk",
    r"com\.alibaba", r"com\.aliyun", r"software\.amazon\.awssdk", r"com\.amazonaws",
    r"\baws-cpp-sdk\b", r"oracle\.jdbc", r"\bojdbc\b", r"\bcx_Oracle\b", r"\boracledb\b",
    r"com\.google\.cloud", r"google\.cloud", r"google-cloud-", r"cloud\.google\.com/go",
    r"com\.azure", r"com\.microsoft\.azure", r"\bazure\.storage\b", r"\bazure\.identity\b", r"azure-mgmt-", r"Microsoft\.Azure", r"github\.com/Azure/azure-sdk-for-go",
    r"github\.com/aws/aws-sdk-go", r"github\.com/aliyun/aliyun-oss-go-sdk", r"github\.com/aliyun/aliyun-(?:cloudapi-|go-sdk)",
    # JS/TS (Node.js): AWS v2/v3, Alibaba, GCP, Azure
    r"@aws-sdk/", r"\baws-sdk\b(?!-go)", r"\bali-oss\b", r"@alicloud/", r"@google-cloud/", r"@azure/",
    # C# / .NET: AWS, Alibaba, GCP, Azure (PascalCase namespaces)
    r"\bAWSSDK\.", r"Amazon\.S3", r"AmazonS3Client", r"Aliyun\.OSS", r"Google\.Cloud\.",
    r"Azure\.Storage", r"Azure\.Identity", r"MicrosoftAzure.Storage",
    r"Oracle\.ManagedDataAccess", r"OracleConnection", r"MySqlConnector", r"MySql\.Data",
    # PHP: AWS/Alibaba/GCP/Azure + Oracle/MySQL drivers (namespaces use backslash; '.' wildcard matches it)
    r"aws/aws-sdk-php", r"aliyuncs/oss-sdk-php", r"google/cloud-", r"microsoft/azure-storage",
    r"Aws.S3", r"OSS.OssClient", r"Google.Cloud", r"oci_connect", r"\bmysqli_connect\b",
    # Ruby: AWS/Alibaba/GCP/Azure + Oracle/MySQL drivers
    r"aws-sdk-s3", r"Aws::S3::", r"Aliyun::OSS", r"Google::Cloud", r"Azure::Storage",
    r"azure-storage-blob", r"ruby-oci8", r"\bOCI8\b", r"\bmysql2\b",
]
EXTS = (".py", ".java", ".kt", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx",
        ".cpp", ".cc", ".h", ".hpp", ".cxx", ".go", ".cs", ".csx", ".php", ".rb",
        ".xml", ".yml", ".yaml", ".properties", ".gradle", ".txt", ".cmake",
        ".mod", ".sum", ".csproj", ".fsproj", ".vbproj", ".props", ".targets")
NAMED = ("pom.xml", "CMakeLists.txt", "go.mod", "go.sum",
         "package.json", "composer.json", "gemfile", "packages.config")


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    rx = re.compile("|".join(PATTERNS))
    hits = []
    for dp, dn, fn in os.walk(root):
        if ".tmb/backup" in dp or "/.git/" in dp:
            continue
        for f in fn:
            p = os.path.join(dp, f)
            if not (f in NAMED or f.endswith(EXTS)):
                continue
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            for m in rx.findall(txt):
                hits.append((p, m))
    if hits:
        print("residual source-SDK references found:")
        for p, m in hits:
            print(f"  {p}: {m}")
        print(f"\n{len(hits)} hit(s) -- migration incomplete.")
        return 1
    print("residual source-SDK scan: OK (0 hits)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
