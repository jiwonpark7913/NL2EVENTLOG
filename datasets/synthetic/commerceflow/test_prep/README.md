# CommerceFlow R23.9 — L23 (DD-neutral-v1)

Synthetic e-commerce order-to-fulfillment operations: customer and seller onboarding, product listing review, orders, payment attempts, inventory allocation and movements, split shipments, returns, refunds, and settlement.

## Dataset statistics

| Tables | Columns | Rows | Declared FKs | Requests | Scenarios | EE / EI / IE |
|---:|---:|---:|---:|---:|---:|---:|
| 23 | 201 | 94,896 | 40 | 120 | 70 | 77 / 23 / 20 |

## Entity–relationship diagram

![CommerceFlow L23 physical schema](erd/ERD_L23.svg)

[Exact column-level foreign-key mappings](erd/README.md)

## Model-facing inputs

| File | Description |
|---|---|
| [database.sqlite](databases/L23/database.sqlite) | L23 relational database snapshot |
| [data_dictionary.json](databases/L23/data_dictionary.json) | DD-neutral-v1 data dictionary |
| [schema.sql](databases/L23/schema.sql) | SQLite DDL |
| [schema_constraints.json](databases/L23/schema_constraints.json) | Physical schema constraints |
| [CommerceFlow_R23_Queries_Only.csv](CommerceFlow_R23_Queries_Only.csv) | 120 natural-language requests and request-type labels |

[Release metadata](release.json) · [File checksums](SHA256SUMS.txt)

The CSV `query_type` field identifies the request type. The cohort comprises 77 EE (64%), 23 EI (19%), and 20 IE (17%) requests. Request identifiers are stable; use the `query_type` field rather than the identifier suffix for classification.

## Reference event logs

The [Gold directory](gold/README.md) contains reference event logs for 70 scenarios, comprising 878,959 event rows. The [request–Gold mapping](gold/request_gold_index.csv) links 120 requests to these logs, corresponding to 1,368,198 request-weighted event rows.

Use only the model-facing database, dictionary, schema, and request text as model inputs. Keep Gold and evaluator-only assets separate from model inputs and retrieval.
