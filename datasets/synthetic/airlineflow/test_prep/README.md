> Historical preparation snapshot. The owner-approved final dataset is [testdata](../testdata/). Do not use this preparation cohort for new experiments.

# AirlineFlow — L15 — test_prep

**Release `test_prep-50-v1`** registers 50 official AirlineFlow L15 evaluation requests. Technical replay passed on the registered database.

Synthetic airline operations at a focal airport: flights, turnarounds, ground handling, reservations, passenger segments, baggage and security screening.

| Tables | Columns | Rows | Requests | Reference scenarios |
|---:|---:|---:|---:|---:|
| 15 | 125 | 80,077 | 50 | 36 |

![AirlineFlow L15 schema](erd/ERD_L15.svg)

## Model-facing inputs

- [SQLite](variants/l15/database.sqlite), [DD](variants/l15/data_dictionary.json), [DDL](variants/l15/schema.sql)
- [Official evaluation questions](main_questions.jsonl), [Requests CSV](requests.csv), [Requests JSONL](requests.jsonl)
- [Release manifest](release.json), [SHA-256 checksums](SHA256SUMS.txt)

The design contains 36 EE, 7 EI and 7 IE requests. Supply only the request text to models. For independent blinded review, use neutral IDs. The [historical 57-request cohort](../../../../old/datasets/synthetic/airlineflow/test_prep_legacy_57/) contains the original questions and release metadata.

## Validation

All 36 scenarios passed reference SQL replay, SQL/Python comparison and witness replay. All 50 request witnesses replayed. The single-case linking check found zero violations. The [release manifest](release.json) records the concentration measurements and the fingerprint of the private evaluator archive. Obtain Gold, reference SQL and witnesses from the maintainer. Independent semantic review and frozen-evaluator integration are pending. See the [audit protocol](audit_protocol.md) for validation details.
