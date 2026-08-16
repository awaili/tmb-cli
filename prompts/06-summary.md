# 06 — Summary phase prompt (execution report)

> Output: `report.md` (Markdown, with blue/green/red counts).

## Placeholders

- `{{PLAN_JSON}}` — the plan.json executed this run
- `{{CHANGES}}` — actual change list (path / +lines / -lines / level / healed? / heal rounds)
- `{{BUILD_TEST_RESULT}}` — final build/test result (pass/fail + last log excerpt)
- `{{UNCERTAIN}}` — list of `tmb-uncertain` manual items (path:line:reason)
- `{{STATS}}` — token usage, elapsed time, file counts, blue/green/red counts

## Body

Using the execution data, produce an "execution report" (Markdown, using the section titles given; add no top-level title). State facts objectively; do not invent data not provided.

Plan:
```json
{{PLAN_JSON}}
```

Actual changes:
```
{{CHANGES}}
```

Build/test result:
{{BUILD_TEST_RESULT}}

Manual items (UNCERTAIN):
```
{{UNCERTAIN}}
```

Stats: {{STATS}}

Emit these sections (level-1 `##`):

## Overview
- One-sentence conclusion (success / partial / failed); migrated file count; blue/green/red counts; total heal rounds; final build/test status; target (Tencent Cloud products / DB mode).

## Compatibility-grade counts
- 🔵 Blue (kept verbatim) N / 🟢 Green (auto-converted) N / 🔴 Red (manual) N; within green, split into succeeded vs healed vs still-failing.

## Change list
- Grouped by language; per file: +lines/-lines, level, healed?, heal rounds. diffstat style.

## Build and test
- Last build/test command and result excerpt; on failure, classify remaining errors by owner (this file / external dependency / manual / target-DB config).
- Residual source-SDK scan result: count of remaining `boto3`/`botocore`/`oss2`/`com.amazonaws`/`software.amazon.awssdk`/`com.aliyun`/`oracle.jdbc`/`cx_Oracle`/`oracledb`/`aws-cpp-sdk` references in the output (target: 0). List each offending file; non-zero means incomplete migration.

## Manual items
- List every `tmb-uncertain` item: location, reason, suggested minimum manual step. Write "none" if empty. Align with plan.json `risks[]`.

## Remaining and next steps
- Incomplete items; unaddressed red items; recommended follow-up: create/provision the target DB with `SQL MODE 'oracle'`; add a COS connectivity test via STS; manually verify red-flag APIs; run Tencent DTS full + incremental data verification between source and target; begin the dual-track run with DTS bidirectional sync and a traffic feature flag; decommission the source only after the target is stable in production.

## Stats
- Reproduce STATS verbatim: token usage, elapsed time, file counts, blue/green/red counts.

Output discipline: emit only the sections above as Markdown; no fences, no top-level title, no greeting.