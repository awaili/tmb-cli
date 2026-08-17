---
name: gcp-sdk-to-tencent
description: This skill should be used when the user asks to "migrate GCP to Tencent Cloud", "replace google-cloud with COS", "convert GCP SDK to Tencent Cloud SDK", "move a Google Cloud app onto Tencent Cloud", or mentions GCP SDKs (google-cloud-storage / google-cloud-pubsub / google-cloud-compute / google-cloud-cpp / cloud.google.com/go / @google-cloud / Google.Cloud / google/cloud-storage / google-cloud-storage gem) with a Tencent Cloud target. It replaces every GCP SDK call with its Tencent Cloud equivalent and retargets databases to TencentDB; output must contain zero GCP SDK references.
version: 0.1.0
recipe: gcp-sdk-to-tencent
target: Tencent Cloud SDK + TencentDB
domain_guide: [domains/java.md, domains/python.md, domains/cpp.md, domains/go.md, domains/javascript.md, domains/csharp.md, domains/php.md, domains/ruby.md]
scope: [application]
intensity: medium
languages: [java, python, cpp, go, javascript, csharp, php, ruby]
---

# gcp-sdk-to-tencent

Migrate application code (Java/Python/C++/Go/JS/C#/PHP/Ruby) from Google Cloud SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. Cloud Storage→COS, Pub/Sub→CMQ/CKafka, Cloud Functions→SCF, Cloud SQL→TencentDB, Firestore→TcaplusDB, BigQuery→CDW, IAM→CAM, Compute Engine→CVM, Cloud Load Balancing→CLB, Cloud CDN→CDN, Cloud DNS→DNSPod.

## When to use

- An application calling GCP services moving to Tencent Cloud.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The CLI injects the matching `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` per file language. Each guide has a `GCP source mappings` table + Tencent SDK usage references; specifics in `references/details.md`.

1. **Assess** -- scan for GCP SDK imports/calls (com.google.cloud, google.cloud, google-cloud-cpp, cloud.google.com/go, @google-cloud, Google.Cloud, google/cloud-storage, Google::Cloud) + Cloud SQL drivers; grade blue/green/red.
2. **Plan** -- emit plan.json; build_changes for pom.xml/requirements.txt/CMakeLists.txt + connection config; items per file.
3. **Transform** -- replace every GCP SDK call with its Tencent Cloud equivalent per the domain guide's SDK usage reference; **zero residual GCP SDK** in output.
4. **Heal** -- feed build errors back; never revert to the GCP SDK to clear an error.
5. **Report** -- blue/green/red counts + residual source-SDK scan result (target 0).

## Verification

Run `scripts/verify.py <output-dir>` -- residual source-SDK hard gate (google.cloud/com.google.cloud/google-cloud-/oracle.jdbc/cx_Oracle/oracledb). Target: 0 hits. COS STS + TencentDB connectivity in `references/details.md`.

## Resources

- `references/details.md` -- per-language GCP→Tencent mappings, build & test, red-flag items.
- `scripts/verify.py` -- residual source-SDK hard-gate scanner.
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` -- GCP→Tencent mapping tables + Tencent SDK usage references (java/python/cpp/go/javascript/csharp/php/ruby).
- `../../prompts/` -- the shared phase engine (`00`-`06`).
