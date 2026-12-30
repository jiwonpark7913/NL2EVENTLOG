# AutomotiveFlow — Reduced-50 (v4.3)

Synthetic automotive manufacturing across sales, procurement, production, quality inspection, and delivery.

## Dataset statistics

| Tables | Columns | Rows | Declared FKs | Requests | Scenarios | EE / EI / IE |
|---:|---:|---:|---:|---:|---:|---:|
| 41 | 281 | 33,382 | 67 | 100 | 60 | 75 / 17 / 8 |

The Reduced-50 snapshot is the thesis database. The ERDs describe the shared relational schema; some row-count annotations refer to the Full snapshot.

## Entity–relationship diagram

![AutomotiveFlow shared-schema overview](erd/ERD_Overview.svg)

[Detailed column-level ERD](erd/ERD_Detail.svg) · [Subsystem diagrams](erd/README.md)

## Model-facing inputs

| File | Description |
|---|---|
| [database.sqlite](model_facing/database.sqlite) | Reduced-50 relational database snapshot |
| [data_dictionary.json](model_facing/data_dictionary.json) | Automotive_vf-mixed-clock-v1 data dictionary |
| [DATA_DICTIONARY.md](model_facing/DATA_DICTIONARY.md) | Human-readable data dictionary |
| [schema.sql](model_facing/schema.sql) | SQLite DDL |
| [requests.jsonl](queries/requests.jsonl) | 100 natural-language requests (AF001–AF100) |
| [requests.csv](queries/requests.csv) | Requests in CSV format |

[Query documentation](queries/README.md) · [Release metadata](release.json) · [Model input checksums](SHA256SUMS.txt) · [Full dataset checksums](SHA256SUMS.ALL.txt)

## Reference event logs

The [Gold directory](gold/README.md) contains a three-column CSV for each of the 100 requests. The 60 distinct scenarios contain 313,298 event rows; across all requests, the logs contain 523,131 request-weighted event rows.

The [Gold release manifest](gold/gold_release.json) identifies the corresponding database and request files. For evaluator-only assets, see the [evaluation configuration](evaluator/official_evaluation_config.json), [reference SQL](evaluator/reference_sql/), [witness SQL](evaluator/witness_sql/), and [request mapping](evaluator/request_mapping.csv).

Use only the model-facing database, dictionary, schema, and request text as model inputs. Keep Gold, evaluator files, and reference-derived annotations separate from model inputs and retrieval.
