# 04 — Transform phase prompt (single file/object rewrite)

> Output: **the full rewritten file content only**. The strictest output discipline.

## Placeholders

- `{{DOMAIN_GUIDE}}` — domain guide
- `{{TARGET}}` — target description
- `{{FILE_PATH}}` / `{{LANGUAGE}}` / `{{OBJ_TYPE}}` (SQL)
- `{{LEVEL}}` — grading for this item: `blue` / `green` / `red`
- `{{CHANGE_SPEC}}` — this file's `change` from plan.json
- `{{GLOBAL_CONVENTIONS}}` — global conventions (dependency versions / region / credentials / naming, from build_changes)
- `{{FILE_CONTENT}}` — full original file content

## Body

Apply the specified Tencent Cloud migration to the file/object below and emit **the full rewritten file content**.

Domain guide:
{{DOMAIN_GUIDE}}

Target: {{TARGET}}
Language: {{LANGUAGE}}　Object type: {{OBJ_TYPE}}　Level: {{LEVEL}}
File: {{FILE_PATH}}

Specific changes to make (CHANGE_SPEC):
{{CHANGE_SPEC}}

Global conventions:
{{GLOBAL_CONVENTIONS}}

Original (FILE_CONTENT):
```
{{FILE_CONTENT}}
```

Output rules (inviolable; violation invalidates the output):

1. **Emit only the rewritten full file content**, from the first line to the last. No ``` fences, no preface/explanation/summary, no diff markers.
2. **Complete.** No `...`, no `/* rest unchanged */`, no ellipsis, no truncation — regardless of file size.
3. **Handle by level:**
   - `blue`: **emit verbatim, change nothing** (compatible item).
   - `green`: apply CHANGE_SPEC, and **only CHANGE_SPEC** — do not spread to unrelated code.
   - `red`: preserve the file's behavior and structure, but **neutralize the unconvertible construct** so it does not run as-is:
     - **SQL**: emit verbatim and insert `-- tmb-uncertain: <reason>` above the problem point (e.g. `UTL_FILE`).
     - **Code (Java/Python/C++/Go/JS/C#/PHP/Ruby)**: an unconvertible SOURCE-SDK call (e.g. DynamoDB→TcaplusDB) must NOT remain live. Replace it with a stub (`raise NotImplementedError("tmb-uncertain: <reason>")` / `var = None  // tmb-uncertain: <reason>` / `var = None  # tmb-uncertain: <reason>` / `panic("tmb-uncertain: <reason>")` / `throw new InvalidOperationException("tmb-uncertain: <reason>")` / `throw new \Exception("tmb-uncertain: <reason>")` / `raise "tmb-uncertain: <reason>"`), so no live source-SDK reference remains; keep the surrounding code working. Do NOT comment out the original line — a commented-out `boto3.client(...)` / `oss2.…` / `com.amazonaws…` still trips the residual scan, so the source-SDK reference must be gone entirely (stub only, no source-SDK text in the comment). Do not force a wrong conversion.
4. **Apply the domain-guide source→target mappings**, only within the CHANGE_SPEC scope. For code items, emit Tencent Cloud SDK calls exactly as shown in the domain guide's "Tencent Cloud SDK usage reference" — match class names, constructor signatures, and region/credential patterns; never leave AWS/Alibaba SDK calls in the output. For `onprem-to-tencent` data-plane retarget, keep the existing client library and only change endpoints/credentials.
5. **Public contract stable:** do not change API signatures, exported symbols, or stored-procedure names/parameters/return types unless CHANGE_SPEC explicitly requires it.
6. Do not touch naming/format/comments/license headers unrelated to CHANGE_SPEC.
7. SQL domain: keep object names and signatures unchanged; when a file contains multiple objects, keep all of them and change only the green items hit; under TDSQL PG Oracle-compatibility mode, do not over-rewrite code that can remain verbatim.
8. **Embedded SQL** (`obj_type: "embedded"`): the file is a host file (MyBatis XML, Java/Python/C++/Go/JS/C#/PHP/Ruby source). Apply `domains/sql.md` mappings **only inside the embedded SQL strings/statements**; preserve the surrounding host code unchanged. Use the host language's comment syntax for `tmb-uncertain` (XML: `<!-- tmb-uncertain: <reason> -->`; Go/JS/C#/PHP: `// tmb-uncertain: <reason>`; Ruby: `# tmb-uncertain: <reason>`). Connection/credential changes belong in `build_changes`, not here.
9. Do not invent non-existent Tencent Cloud SDK classes/packages or TencentDB functions; if uncertain, preserve the original and mark `tmb-uncertain`.
10. **Zero residual source SDK (unconditional, regardless of CHANGE_SPEC or level).** The output must contain no source-SDK references **anywhere, including comments** — no `boto3`/`botocore`, no `com.amazonaws.*`/`software.amazon.awssdk.*`, no `oss2`/`com.aliyun.*`/`aliyun-python-sdk-*`, no `google.cloud.*`/`com.azure.*`, no `oracle.jdbc.*`/`ojdbc`/`cx_Oracle`/`oracledb`, no AWS/Alibaba/GCP/Azure endpoints/regions/credentials. **Any source-SDK call present in the input that is not converted to a Tencent equivalent MUST be stubbed** (`raise NotImplementedError("tmb-uncertain: ...")` / `var = None  // tmb-uncertain: ...`) — even if CHANGE_SPEC did not mention it, and even on a `red` item. Do NOT leave the source-SDK call in a comment (a commented-out `boto3.client(...)` still trips the residual scan); the stub's `tmb-uncertain` comment must describe the change without naming the source SDK. Never leave source-SDK code in the output.

Output: the full rewritten file content, with no additional text.