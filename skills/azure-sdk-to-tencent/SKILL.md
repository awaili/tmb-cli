---
name: azure-sdk-to-tencent
description: This skill should be used when the user asks to "migrate Azure to Tencent Cloud", "replace Azure Blob with COS", "convert Azure SDK to Tencent Cloud SDK", "move an Azure app onto Tencent Cloud", or mentions Azure SDKs (azure-storage-blob / azure-identity / azure-mgmt-* / com.azure / azure-sdk-for-go / @azure / Azure.Storage / Azure.Identity / MicrosoftAzure.Storage / azure-storage-blob gem) with a Tencent Cloud target. It replaces every Azure SDK call with its Tencent Cloud equivalent and retargets databases to TencentDB; output must contain zero Azure SDK references.
version: 0.1.0
recipe: azure-sdk-to-tencent
target: Tencent Cloud SDK + TencentDB
domain_guide: [domains/java.md, domains/python.md, domains/cpp.md, domains/go.md, domains/javascript.md, domains/csharp.md, domains/php.md, domains/ruby.md]
scope: [application]
intensity: medium
languages: [java, python, cpp, go, javascript, csharp, php, ruby]
---

# azure-sdk-to-tencent

Migrate application code (Java/Python/C++/Go/JS/C#/PHP/Ruby) from Azure SDKs to Tencent Cloud SDKs and retarget databases to TencentDB. Blob Storage→COS, Queue/Service Bus→CMQ, Event Hubs→CKafka, Azure Functions→SCF, Azure SQL→TencentDB, Cosmos DB→TcaplusDB, Entra ID→CAM, VM→CVM, Load Balancer→CLB, CDN→CDN, Azure DNS→DNSPod.

## When to use

- An application calling Azure services moving to Tencent Cloud.

## Procedure

Drive the four-phase engine in `../../prompts/` (assess → plan → transform → heal → report). The CLI injects the matching `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` per file language. Each guide has an `Azure source mappings` table + Tencent SDK usage references; specifics in `references/details.md`.

1. **Assess** -- scan for Azure SDK imports/calls (com.azure, azure.storage, azure.identity, azure-mgmt-, Microsoft.Azure, azure-sdk-for-go, @azure, Azure.Storage, Azure.Identity, MicrosoftAzure.Storage, Azure::Storage) + Azure SQL drivers; grade blue/green/red.
2. **Plan** -- emit plan.json; build_changes for pom.xml/requirements.txt/CMakeLists.txt + connection config; items per file.
3. **Transform** -- replace every Azure SDK call with its Tencent Cloud equivalent per the domain guide's SDK usage reference; **zero residual Azure SDK** in output.
4. **Heal** -- feed build errors back; never revert to the Azure SDK to clear an error.
5. **Report** -- blue/green/red counts + residual source-SDK scan result (target 0).

## Verification

Run `scripts/verify.py <output-dir>` -- residual source-SDK hard gate (com.azure/azure.storage/azure.identity/azure-mgmt-/com.microsoft.azure/oracle.jdbc/cx_Oracle/oracledb). Target: 0 hits. COS STS + TencentDB connectivity in `references/details.md`.

## Resources

- `references/details.md` -- per-language Azure→Tencent mappings, build & test, red-flag items.
- `scripts/verify.py` -- residual source-SDK hard-gate scanner.
- `assets/plan.example.json` -- a concrete example `plan.json` for this recipe.
- `../../domains/{java,python,cpp,go,javascript,csharp,php,ruby}.md` -- Azure→Tencent mapping tables + Tencent SDK usage references (java/python/cpp/go/javascript/csharp/php/ruby).
- `../../prompts/` -- the shared phase engine (`00`-`06`).
