# CommerceFlow R23.8 — Compatibility candidate (L23)

**Technical dataset validation passed; independent semantic review and Native integration remain pending. Not production-ready.**

Additive candidate based on [R23.7](../r23_7/README.md). The database, dictionary, DDL and constraints are byte-identical to R23.7. CF314 now requests stock transfer departures and receipts grouped by warehouse rather than by the shared transfer identifier. CF103-IE is reclassified as EE based on its explicit grouping wording; the opaque query ID is retained. Use the CSV `query_type` column, not the ID suffix, for mode analysis. The cohort remains 120 requests / 70 scenarios (75 EE, 25 EI, 20 IE).

The model-only ZIP `CommerceFlow_R23_8_Compatibility_Candidate_Model_Inputs.zip` (3,374,389 bytes; SHA-256 `57d23f0ddfca32a71cf429513576ba0233badd558f9b185f3736dd1381c0841b`) is distributed separately. **SQLite and ZIP binary are not included in this Git directory.** Verify member hashes against release.json. Private evaluator files must be delivered separately. Use only matching R23.8 evaluator artifacts. The dataset-level change does not resolve typed-key serialization or Native adapter compatibility; those checks are required before evaluation. No Method or scorer change.
