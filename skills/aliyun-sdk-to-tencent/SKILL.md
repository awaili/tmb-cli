---
name: aliyun-sdk-to-tencent
description: This skill should be used when the user asks to "migrate Alibaba Cloud to Tencent Cloud", "replace oss2 with COS", "convert Aliyun SDK to Tencent Cloud SDK", "move an Alibaba-Cloud app onto Tencent Cloud", or mentions Alibaba Cloud SDKs (oss2 / aliyun-sdk / aliyun-java-sdk / aliyun-oss-go-sdk / ali-oss / Aliyun.OSS / aliyuncs-oss-php / aliyun-oss gem) with a Tencent Cloud target. It replaces every Alibaba SDK call with its Tencent Cloud equivalent and retargets databases to TencentDB; output must contain zero Alibaba SDK references.
version: 0.1.0
recipe: aliyun-sdk-to-tencent
target: Tencent Cloud SDK + TencentDB
domain_guide: [domains/java.md, domains/python.md, domains/cpp.md, domains/go.md, domains/javascript.md, domains/csharp.md, domains/php.md, domains/ruby.md]
scope: [application]
intensity: medium
languages: [java, python, cpp, go, javascript, csharp, php, ruby]
---

# aliyun-sdk-to-tencent

Migrate application code (Java/Python/C++/Go/JS/C#/PHP/Ruby) from Alibaba Cloud SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. OSS→COS, MQ(RocketMQ)→CKafka/CMQ, FC→SCF, RDS→TencentDB, RAM→CAM, STS→STS. Same shape as the AWS recipe, sourced from Alibaba Cloud.

## When to use

- An application calling Alibaba Cloud services (`oss2` / `aliyun-sdk-*` / Alibaba C++ SDK) moving to Tencent Cloud.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The CLI injects the matching `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` per file language. Mappings + Tencent SDK usage references are in those guides; specifics in `references/details.md`.

1. **Assess** -- scan for Alibaba SDK imports/calls (oss2, com.aliyun, aliyun-python-sdk, Alibaba C++ SDK, aliyun-oss-go-sdk, ali-oss, Aliyun.OSS, aliyuncs/oss-sdk-php, aliyun-oss) + Oracle/MySQL drivers; grade blue/green/red.
2. **Plan** -- emit plan.json; build_changes for pom.xml/requirements.txt/CMakeLists.txt + connection config; items per file.
3. **Transform** -- replace every Alibaba SDK call with its Tencent Cloud equivalent; **zero residual Alibaba SDK** in output.
4. **Heal** -- feed build errors back; never revert to the Alibaba SDK to clear an error.
5. **Report** -- blue/green/red counts + residual source-SDK scan result (target 0).

## Verification

Run `scripts/verify.py <output-dir>` -- residual source-SDK hard gate (oss2/com.aliyun/aliyun-python-sdk/Alibaba C++ SDK/oracle.jdbc/cx_Oracle/oracledb). Target: 0 hits. COS STS + TencentDB connectivity in `references/details.md`.

## Resources

- `references/details.md` -- per-language mappings, build & test, red-flag items.
- `scripts/verify.py` -- residual source-SDK hard-gate scanner.
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` -- Alibaba→Tencent mapping tables + Tencent SDK usage references (java/python/cpp/go/javascript/csharp/php/ruby).
- `../../prompts/` -- the shared phase engine (`00`-`06`).
