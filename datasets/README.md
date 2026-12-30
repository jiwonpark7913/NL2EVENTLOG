# Thesis evaluation datasets

NL2EventLog uses three synthetic relational database benchmarks representing airline operations, automotive manufacturing, and e-commerce fulfillment. Each dataset includes a SQLite database, a data dictionary, a database schema, natural-language event log extraction requests, and reference event logs for evaluation.

## Dataset statistics

| Dataset | Snapshot | Tables | Columns | Rows | Requests | Scenarios | EE / EI / IE |
|---|---|---:|---:|---:|---:|---:|---:|
| [AirlineFlow](synthetic/airlineflow/testdata/) | L15 | 15 | 125 | 80,077 | 50 | 36 | 50 / 0 / 0 |
| [AutomotiveFlow](synthetic/automotiveflow/test_prep/) | Reduced-50 (v4.3) | 41 | 281 | 33,382 | 100 | 60 | 75 / 17 / 8 |
| [CommerceFlow](synthetic/commerceflow/test_prep/) | L23 (R23.9) | 23 | 201 | 94,896 | 120 | 70 | 77 / 23 / 20 |

Request types: EE = explicit case and activities; EI = explicit case, implicit activities; IE = implicit case, explicit activities.

## Dataset access

| Dataset | SQLite database | Data dictionary | Requests | ERD |
|---|---|---|---|---|
| AirlineFlow | [SQLite](synthetic/airlineflow/testdata/model_inputs/database.sqlite) | [JSON](synthetic/airlineflow/testdata/model_inputs/data_dictionary.json) | [CSV](synthetic/airlineflow/testdata/model_inputs/requests.csv) | [ERD (HTML)](synthetic/airlineflow/testdata/validation/Human_Review.html) |
| AutomotiveFlow | [SQLite](synthetic/automotiveflow/test_prep/model_facing/database.sqlite) | [JSON](synthetic/automotiveflow/test_prep/model_facing/data_dictionary.json) | [CSV](synthetic/automotiveflow/test_prep/queries/requests.csv) | [ERD (SVG)](synthetic/automotiveflow/test_prep/erd/ERD_Overview.svg) |
| CommerceFlow | [SQLite](synthetic/commerceflow/test_prep/databases/L23/database.sqlite) | [JSON](synthetic/commerceflow/test_prep/databases/L23/data_dictionary.json) | [CSV](synthetic/commerceflow/test_prep/CommerceFlow_R23_Queries_Only.csv) | [ERD (SVG)](synthetic/commerceflow/test_prep/erd/ERD_L23.svg) |

The ERDs describe the physical relational schemas. Each dataset directory provides its release manifest and checksums for identifying the corresponding files. Reference event logs (Gold) and evaluator-only assets must remain separate from model inputs and retrieval. For experiment input requirements, see [repository instructions](../AGENTS.md).
