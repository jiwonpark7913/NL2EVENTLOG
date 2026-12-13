# CommerceFlow R23.9 — L23 (DD-neutral-v1) — test_prep

**Preparation version: `test_prep`.** The original dataset release and dictionary edition remain recorded in `release.json`. Final semantic and evaluator approval is separate.

Synthetic e-commerce order-to-fulfillment operations: customer and seller onboarding, product listing review, orders, payment attempts, inventory allocation and movements, split shipments, returns, refunds and settlement.

| Tables | Columns | Rows | Requests | Scenarios |
|---:|---:|---:|---:|---:|
| 23 | 201 | 94,896 | 120 | 70 |

## Entity–relationship diagram

![CommerceFlow L23 physical schema](erd/ERD_L23.svg)

[Exact column-level FK mappings](erd/README.md).

## Model-facing inputs

| File | Description |
|---|---|
| [database.sqlite](databases/L23/database.sqlite) | Public read-only L23 snapshot |
| [data_dictionary.json](databases/L23/data_dictionary.json) | Current neutral DD |
| [schema.sql](databases/L23/schema.sql) | SQLite DDL |
| [schema_constraints.json](databases/L23/schema_constraints.json) | Physical constraints |
| [CommerceFlow_R23_Queries_Only.csv](CommerceFlow_R23_Queries_Only.csv) | 120 requests; send only query text |
| [release.json](release.json) | Registered snapshot and archive fingerprints |
| [SHA256SUMS.txt](SHA256SUMS.txt) | Current input hashes |

## Release and evaluator access

**Technical dataset validation passed; independent semantic review and Native integration remain pending. Not production-ready.**

Additive candidate based on [R23.8](https://github.com/jiwonpark7913/NL2EVENTLOG/tree/e0e6d78b86ed851538285aa9d8d6dc002597d3d6/datasets/synthetic/commerceflow/r23_8). Five requests were revised to align with the supported single-case-per-occurrence scope. DB, DDL and constraints are byte-identical to R23.8. The current DD is revision R23.9-DD-neutral-v1 (eight description-only changes). The cohort remains 120 requests / 70 scenarios (75 EE, 25 EI, 20 IE). Use the CSV `query_type` column rather than ID suffixes for mode analysis.

The public SQLite snapshot and R23.9-DD-neutral-v1 are available from the same commit. Run `sha256sum --check SHA256SUMS.txt` from this directory to verify the inputs.

For archival transport, the original model-only ZIP `CommerceFlow_R23_9_Attribution_Candidate_Model_Inputs.zip` (3,374,305 bytes, SHA-256 `7055c4cbbfac2593fc1c398a729a65aa44fcd4f2f75a3d4cd47f7b411c8d3356`) remains external. Verify its hash and member hashes against the historical manifest before replacing its DD with the current GitHub JSON and checking the current checksums.

Obtain the matching private evaluator separately and complete independent semantic and Native integration checks before official evaluation. Keep evaluator artifacts outside model inputs.

## Dictionary revision

[Eight exact description changes](DD_CHANGES.json) remove explicit extraction guidance while retaining code meanings and schema declarations. The DB, requests and reference specification are unchanged by this edit. Structural JSON comparison passed; independent semantic review, database/reference replay, and Native integration have not been rerun. Rebuild DD-dependent EEGs before new evaluation.
