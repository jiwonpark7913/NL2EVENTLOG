# Thesis evaluation datasets

The current preparation release is **`test_prep`** for all three datasets. It preserves the registered source snapshots and does not imply final evaluation approval.

Each benchmark comprises a fixed relational database, descriptive DD, natural-language requests and separately managed reference event logs. The ERDs describe physical schemas, not EEGs or Gold.

| Dataset | Snapshot | Requests | EE / EI / IE | Public SQLite | ERD |
|---|---|---:|---|---|---|
| [AirlineFlow](synthetic/airlineflow/test_prep/) | L15, 80,077 rows | 50 | 36 / 7 / 7 (design) | [database.sqlite](synthetic/airlineflow/test_prep/variants/l15/database.sqlite) | [L15 ERD](synthetic/airlineflow/test_prep/erd/ERD_L15.svg) |
| [AutomotiveFlow](synthetic/automotiveflow/test_prep/) | Reduced-50, 33,382 rows | 100 | 60 / 20 / 20 (design) | [database.sqlite](synthetic/automotiveflow/test_prep/model_facing/database.sqlite) | [Overview](synthetic/automotiveflow/test_prep/erd/ERD_Overview.svg) |
| [CommerceFlow](synthetic/commerceflow/test_prep/) | L23, 94,896 rows | 120 | 75 / 25 / 20 | [database.sqlite](synthetic/commerceflow/test_prep/databases/L23/database.sqlite) | [L23 ERD](synthetic/commerceflow/test_prep/erd/ERD_L23.svg) |

EE: case and activities explicit; EI: case explicit, activities implicit; IE: case implicit, activities explicit. These are registered design labels; independent semantic review remains separate. Send only the request text to the model.

## How to use

1. Select a dataset README and pin the repository commit and DD edition.
2. Download the SQLite snapshot from the pinned commit and verify its SHA-256 against the release manifest.
3. Verify DB, DD, schema and request provenance. Obtain evaluator-only material separately, check the release’s evaluation status and run [preflight](../AGENTS.md).
4. Build an EEG once on the DB/DD, then run requests against the same snapshot.

See [archived datasets](../old/datasets/) for historical research, not current evaluation.
