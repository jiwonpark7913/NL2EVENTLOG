# AutomotiveFlow — Reduced-50 / Automotive_vf — test_prep

**Preparation version: `test_prep`.** The original dataset release and dictionary edition remain recorded in `release.json`. Final semantic and evaluator approval is separate.

Synthetic automotive manufacturing across sales, procurement, production, quality inspection and delivery. The thesis uses 41 tables, 281 columns and 33,382 rows. The schema has 67 declared FK constraints; the 100-request design covers 60 scenarios (60 EE, 20 EI, 20 IE). The Full 65,493-row release shares the schema but is not the thesis DB.

## Entity–relationship diagram

![AutomotiveFlow shared-schema overview](erd/ERD_Overview.svg)

[Detailed column-level ERD](erd/ERD_Detail.svg) · [Subsystem diagrams](erd/README.md). These drawings describe the common schema; any full-release row-count annotations are historical.

## Inputs and access

| File | Description |
|---|---|
| [database.sqlite](model_facing/database.sqlite) | Public read-only Reduced-50 snapshot |
| [data_dictionary.json](model_facing/data_dictionary.json) | Automotive_vf-mixed-clock-v1 DD, mixed timestamp wording and clarified business meanings |
| [DATA_DICTIONARY.md](model_facing/DATA_DICTIONARY.md) | Human-readable DD |
| [schema.sql](model_facing/schema.sql) | Shared RC3.9 schema |
| [requests.jsonl](queries/requests.jsonl) | Public test_prep-query-gold-v3 request text; verify against reduced evaluator cohort |
| [requests.csv](queries/requests.csv) | Same public request registry |
| [query documentation](queries/README.md) | Reference-derived aggregate documentation, not model input |
| [release.json](release.json) | Snapshot fingerprints and validation |
| [SHA256SUMS.txt](SHA256SUMS.txt) | Model input hashes |

Verify the SQLite snapshot and the other model inputs with `sha256sum --check SHA256SUMS.txt` from this directory. Obtain the matching Reduced-50 evaluator separately from the maintainer.

## Adjudication inputs

The five files in [SHA256SUMS.txt](SHA256SUMS.txt) match the [v3 registration commit](https://github.com/jiwonpark7913/NL2EVENTLOG/tree/35bf7c088f874ca780c6a9370af4f8ea780ed5d5/datasets/synthetic/automotiveflow/test_prep). The registered inputs pair the Reduced-50 SQLite snapshot and `Automotive_vf-mixed-clock-v1` dictionary with the 100 `test_prep-query-gold-v3` requests. Compare the hashes of the DB, dictionary, and request files supplied to each independent reviewer with this list before joining reviewer results to the evaluator.

[DD_CHANGES.json](DD_CHANGES.json) records the dictionary edits. [REQUEST_CHANGES.json](REQUEST_CHANGES.json) records the five v3 request changes. The older RC3.9 reconstructed evaluation snapshot has the same DB and DDL hashes and different dictionary and request hashes.

The [release manifest](release.json) identifies the private evaluator by filename, size, and SHA-256. Obtain that artifact from the maintainer for the original per-request design labels, scenario mappings, extraction rules, Reference SQL, Gold witnesses, and event logs.

The public DD is an optional revision for the reduced snapshot, not proof that it is the exact edition used for every thesis result. Pin the approved DD and verify reduced request/Gold mapping before evaluation. The thesis reports 361 technical checks and scenario/occurrence validation; this reorganization does not rerun them. The archived [Full release](../../../../old/datasets/synthetic/automotiveflow/v1_0_final/) is for historical reproduction only.

Do not provide ERD annotations, aggregate reference statistics or evaluator files to models.


## Dictionary wording revision

`Automotive_vf-mixed-clock-v1` restores Actual in 20 of the 76 timestamp descriptions that began with Actual in the archived Full dictionary, clarifies 25 other descriptions without using Actual, and keeps 31 unchanged from Automotive_vf. DB, schema, requests, codes and reference definitions remain unchanged. Physical occurrence and administrative or system recording remain distinct. See [DD_CHANGES.json](DD_CHANGES.json) for exact edits. Structural comparison passed; independent semantic review and model regression have not been run. Rebuild EEGs tied to the previous DD hash.


## Request and reference revision

`test_prep-query-gold-v1` clarifies four requests without changing the registered request count, database or dictionary. The revised reference candidate is distributed externally only. The exact archive fingerprint and validation status are recorded in `release.json`. No Gold, witness SQL, or private scenario mapping is published here. A separate semantic re-review and frozen evaluator integration are required before official evaluation.


## Scope-diversity revision v2

`test_prep-query-gold-v2` revises nine requests across five scenarios to reduce single-event dependency while preserving 100 requests, 60 scenarios, the database and dictionary. All scenario and query SQL/witness replays pass. Existing multi-case occurrence mappings in three scenarios still require scope review; final semantic and production evaluator approval remain pending. The revised private evaluator archive is pinned in `release.json`. No private reference or scenario mapping is published here.


## Case-scope revision v3

`test_prep-query-gold-v3` revises five requests across three scenarios while retaining their case notions. The reconstructed private reference candidate now passes the single-case-per-occurrence check in all 60 scenarios, using both occurrence identifiers and physical witness coordinates. All 60 scenario and 100 query replay checks pass. DB, DD and the other 57 scenario-specific artifacts are unchanged. The private archive is pinned in `release.json`. Independent semantic/class review and production evaluator integration remain pending.
