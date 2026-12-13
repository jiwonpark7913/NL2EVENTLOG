# CommerceFlow R23.9 — L23 (DD-neutral-v1)

**Final dataset frozen (2026-12-14).** This freezes the dataset and its matching private evaluator, not experiment execution readiness. The existing `test_prep` path is retained for stable references.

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
| [data_dictionary.json](databases/L23/data_dictionary.json) | Frozen neutral DD |
| [schema.sql](databases/L23/schema.sql) | SQLite DDL |
| [schema_constraints.json](databases/L23/schema_constraints.json) | Physical constraints |
| [CommerceFlow_R23_Queries_Only.csv](CommerceFlow_R23_Queries_Only.csv) | 120 requests; send only query text |

Verify the model-facing files against [SHA256SUMS.txt](SHA256SUMS.txt) with `sha256sum --check SHA256SUMS.txt` from this directory. [release.json](release.json) records the frozen input identities, Gold publication, and validation status. The DB, schema, constraints and DD are unchanged from the preceding public candidate. Two request texts and two request-type labels were revised following independent semantic review. The final cohort is 77 EE, 23 EI, 20 IE. Use the CSV `query_type` field, not stable ID suffixes, for mode analysis.

## Validation and experiment readiness

Independent semantic review and adjudication are complete. The matching private evaluator passed all 70 scenario and 120 request reference replays and physical/joint self-matches. The private evaluator remains separately distributed.

Offline Native 1.2.5.dev9 controls matched 115 of 120 requests. CF008, CF097 and CF103 exercise join paths outside the frozen method’s support. The public-only EEG build hit a Native scalability limit with `gpt-4o-mini-2024-07-18`. The provider rejected repair call 47 (`database_understanding_repair`) at 168,424 input tokens against a 128,000-token context limit. The dataset freeze retains all 120 requests and 70 scenarios. Full-experiment readiness remains pending. Apply the frozen scoring rules to executed request failures and record upstream build failures and unexecuted requests separately.

## Public Gold for evaluation

[Gold event logs](gold/README.md) cover 70 scenarios with 878,959 events. The [Request–Gold mapping](gold/request_gold_index.csv) links 120 requests to those logs, for 1,368,198 events when counted once per request. Verify the files with `cd gold && sha256sum --check SHA256SUMS.txt`.

Use only the model-facing files listed above for experiment inputs and retrieval. Keep the entire `gold/` directory outside prompts, model and worker file allowlists, and all retrieval corpora and indexes. Make Gold available to the evaluator only, and restrict model and retrieval workers to an isolated snapshot of the listed files.

## Dictionary revision

[Eight exact description changes](DD_CHANGES.json) remove explicit extraction guidance while retaining code meanings and schema declarations. DD-neutral-v1 is preserved byte-for-byte. Use only the public model inputs for model execution; keep private evaluator assets outside model inputs.
