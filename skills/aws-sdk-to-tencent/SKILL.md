---
name: aws-sdk-to-tencent
description: This skill should be used when the user asks to "migrate AWS to Tencent Cloud", "replace boto3 with COS", "convert AWS SDK to Tencent Cloud SDK", "move an AWS app onto Tencent Cloud", or mentions AWS SDKs (boto3 / aws-java-sdk / aws-cpp-sdk) with a Tencent Cloud target. It replaces every AWS SDK call with its Tencent Cloud equivalent and retargets databases to TencentDB; output must contain zero AWS SDK references.
version: 0.1.0
recipe: aws-sdk-to-tencent
target: Tencent Cloud SDK + TencentDB
domain_guide: [domains/java.md, domains/python.md, domains/cpp.md]
scope: [application]
intensity: medium
languages: [java, python, cpp]
---

# aws-sdk-to-tencent

Migrate application code (Java/Python/C++) from AWS SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. S3→COS, SQS/SNS→CMQ, Kinesis→CKafka, SES→SES, SMS→SMS, RDS/Aurora→TencentDB, IAM/STS→CAM/STS, EC2→CVM, ELB→CLB, CloudWatch→Monitor, CloudFront→CDN, Route53→DNSPod.

## When to use

- An application calling AWS services moving to Tencent Cloud.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The CLI injects the matching `../../domains/{java,python,cpp}.md` per file language. Full mappings + Tencent SDK usage references are in those guides; recipe specifics in `references/details.md`.

1. **Assess** -- scan for AWS SDK imports/calls (boto3, com.amazonaws, software.amazon.awssdk, aws-cpp-sdk) + Oracle/MySQL drivers; grade blue/green/red.
2. **Plan** -- emit plan.json; build_changes for pom.xml/requirements.txt/CMakeLists.txt + connection config (application.yml/.env/settings.py); items per file.
3. **Transform** -- replace every AWS SDK call with its Tencent Cloud equivalent per the domain guide's SDK usage reference; **zero residual AWS SDK** in output.
4. **Heal** -- feed build errors back; never revert to the AWS SDK to clear an error.
5. **Report** -- blue/green/red counts + residual source-SDK scan result (target 0).

## Verification

Run `scripts/verify.py <output-dir>` -- residual source-SDK hard gate (boto3/botocore/com.amazonaws/software.amazon.awssdk/aws-cpp-sdk/oracle.jdbc/cx_Oracle/oracledb). Target: 0 hits. COS STS + TencentDB connectivity in `references/details.md`.

## Resources

- `references/details.md` -- per-language mappings, build & test, red-flag items.
- `scripts/verify.py` -- residual source-SDK hard-gate scanner.
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/{java,python,cpp}.md` -- AWS→Tencent mapping tables + Tencent SDK usage references (java/python/cpp).
- `../../prompts/` -- the shared phase engine (`00`-`06`).
