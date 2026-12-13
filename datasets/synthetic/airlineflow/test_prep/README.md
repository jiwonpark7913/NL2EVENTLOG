# AirlineFlow — L15 (R20261205-RC) — test_prep

**Preparation version: `test_prep`.** The original dataset release and dictionary edition remain recorded in `release.json`. Final semantic and evaluator approval is separate.

Synthetic airline operations at a focal airport: flights, turnarounds, ground handling, reservations, ticketed passenger segments, baggage and security screening.

| Tables | Columns | Rows | Main requests |
|---:|---:|---:|---:|
| 15 | 125 | 80,077 | 57 |

## Entity–relationship diagram

![AirlineFlow L15 schema](erd/ERD_L15.svg)

## Model-facing inputs

| File | Description |
|---|---|
| [database.sqlite](variants/l15/database.sqlite) | Read-only L15 snapshot |
| [data_dictionary.json](variants/l15/data_dictionary.json) | Standard-v1 operational DD |
| [schema.sql](variants/l15/schema.sql) | Physical DDL |
| [main_questions.jsonl](main_questions.jsonl) | 57 main requests; send text only |
| [release.json](release.json) | File hashes and audit status |

Example (Q13): “For each checked bag on each flight it travels on, extract its acceptance and loading into the aircraft hold as an event log. Preserve recorded partial traces; do not invent missing events.”

The registered cohort contains 12 pilot and 60 test requests. The main cohort excludes Q52, Q56 and Q60 (II); it has 51 EE, 3 EI and 3 IE. Other nested variants are retained for release integrity, not the thesis main comparison.

## Validation and evaluator access

The release records 72 independent relational reference replays (514,324 occurrences), not a fresh SQLite-engine or Native scorer run. Human semantic signoff and operational integration remain pending. See [audit protocol](audit_protocol.md). The private evaluator export is separate. Historical Gold/PI/ESpec and stale DFG files are archived, not valid current inputs; public history remains accessible. Do not supply archived answers to models.
