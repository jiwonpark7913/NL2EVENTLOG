# AutomotiveFlow — Reduced-50 / Automotive_vf

Synthetic automotive manufacturing across sales, procurement, production, quality inspection and delivery. The thesis uses 41 tables, 281 columns and 33,382 rows. The schema has 67 declared FK constraints; the 100-request design covers 60 scenarios (60 EE, 20 EI, 20 IE). The Full 65,493-row release shares the schema but is not the thesis DB.

## Entity–relationship diagram

![AutomotiveFlow shared-schema overview](erd/ERD_Overview.svg)

[Detailed column-level ERD](erd/ERD_Detail.svg) · [Subsystem diagrams](erd/README.md). These drawings describe the common schema; any full-release row-count annotations are historical.

## Inputs and access

| File | Description |
|---|---|
| [data_dictionary.json](model_facing/data_dictionary.json) | Automotive_vf DD, revised timestamp descriptions and removed extraction instructions |
| [DATA_DICTIONARY.md](model_facing/DATA_DICTIONARY.md) | Human-readable DD |
| [schema.sql](model_facing/schema.sql) | Shared RC3.9 schema |
| [requests.jsonl](queries/requests.jsonl) | Public RC3.9 request text; verify against reduced evaluator cohort |
| [requests.csv](queries/requests.csv) | Same public request registry |
| [query documentation](queries/README.md) | Reference-derived aggregate documentation, not model input |

**Reduced-50 SQLite and its matching evaluator are external and not bundled here.** Obtain the exact database from the maintainer. Registered SQLite SHA-256:

`3b74422f21ff6ba4910dc37a2307edf7391a1426583a960466ebe2859e282070`

The public DD is an optional revision for the reduced snapshot, not proof that it is the exact edition used for every thesis result. Pin the approved DD and verify reduced request/Gold mapping before evaluation. The thesis reports 361 technical checks and scenario/occurrence validation; this reorganization does not rerun them. The archived [Full release](../../../../old/datasets/synthetic/automotiveflow/v1_0_final/) is for historical reproduction only.

Do not provide ERD annotations, aggregate reference statistics or evaluator files to models.
