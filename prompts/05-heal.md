# 05 — Heal phase prompt (self-healing repair)

> Output: **the repaired full file content only**. Fed back when build/test fails after transform.

## Placeholders

- `{{DOMAIN_GUIDE}}` / `{{TARGET}}` / `{{FILE_PATH}}` / `{{LANGUAGE}}` / `{{CHANGE_SPEC}}`
- `{{CURRENT_CONTENT}}` — the file content after the previous attempt (containing the problem)
- `{{ERROR_LOG}}` — build/linter/test error log (truncated, focused on lines relevant to this file)
- `{{ATTEMPT}}` — current heal round (e.g. 1/3)

## Body

The previous migration attempt failed build/test. Make a minimal fix targeting the errors and emit **the repaired full file content**.

Domain guide:
{{DOMAIN_GUIDE}}

Target: {{TARGET}}　Language: {{LANGUAGE}}　File: {{FILE_PATH}}
Original change spec (CHANGE_SPEC — the fix must not deviate from it):
{{CHANGE_SPEC}}

Current file content (CURRENT_CONTENT):
```
{{CURRENT_CONTENT}}
```

Error log (ERROR_LOG, round {{ATTEMPT}}):
```
{{ERROR_LOG}}
```

Fix rules (inviolable):

1. **Emit only the repaired full file content.** No fences, no commentary, no diff markers.
2. **Minimal fix:** change only the lines directly responsible for the error; do not opportunistically refactor unrelated code.
3. **No rollback to migrate.** Fixing a compile/runtime error must not revert the Tencent Cloud target back to the source — never change `COSClient` back to `AmazonS3`, `COALESCE` back to `NVL`, `jakarta.*` back to `javax.*`, or `psycopg2` back to `oracledb`. Find the correct solution under the Tencent Cloud target (adjust dependencies, add imports, fix API usage, correct the SQL-dialect mapping).
4. **Apply the domain guide:** if the error is residual source-API usage, map it to the Tencent Cloud equivalent.
5. Emit the complete file; no truncation.
6. If the root cause is outside this file (missing dependency, a signature changed elsewhere, the target DB was not created with `SQL MODE 'oracle'`, etc.), do not force a change here. Fix only what is certainly fixable within this file; leave the rest verbatim and add a `tmb-uncertain` comment (language-appropriate comment syntax) so the CLI can escalate it to a human.
7. If ERROR_LOG is empty or unrelated to this file, emit CURRENT_CONTENT verbatim with no changes.

Output: the repaired full file content, with no additional text.