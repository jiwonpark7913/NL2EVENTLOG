# Thesis evaluation datasets

Each benchmark comprises a fixed relational database, descriptive DD, natural-language requests and separately managed reference event logs. The ERDs describe physical schemas, not EEGs or Gold.

| Dataset | Snapshot | Requests | EE / EI / IE | ERD |
|---|---|---:|---|---|
| [AirlineFlow](synthetic/airlineflow/r20261205_rc/) | L15, 80,077 rows | 57 | 51 / 3 / 3 | [L15 ERD](synthetic/airlineflow/r20261205_rc/erd/ERD_L15.svg) |
| [AutomotiveFlow](synthetic/automotiveflow/Automotive_vf/) | Reduced-50, 33,382 rows | 100 | 60 / 20 / 20 (design) | [Overview](synthetic/automotiveflow/Automotive_vf/erd/ERD_Overview.svg) |
| [CommerceFlow](synthetic/commerceflow/r23_9/) | L23, 94,896 rows | 120 | 75 / 25 / 20 | [L23 ERD](synthetic/commerceflow/r23_9/erd/ERD_L23.svg) |

EE: case and activities explicit; EI: case explicit, activities implicit; IE: case implicit, activities explicit. These are registered design labels; independent semantic review remains separate. Send only the request text to the model.

## How to use

1. Select a dataset README and pin the repository commit and DD edition.
2. Obtain the exact SQLite snapshot; AutomotiveFlow Reduced-50 and CommerceFlow DBs are external. Do not substitute archived Full.
3. Verify DB, DD, schema and request provenance. Obtain evaluator-only material separately and run [preflight](../AGENTS.md).
4. Build an EEG once on the DB/DD, then run requests against the same snapshot.

See [archived datasets](../old/datasets/) for historical research, not current evaluation.
