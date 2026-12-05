# CommerceFlow R23.4 (L23)

**Dataset verification: PASS.** Public text registration; the exact public ZIP must still be transferred. Native integration is not certified by this dataset-only verification.

R23.4 changes only four descriptions in the R23.3 data dictionary. Original simulator and source occurrence/transition records support the clarified business-event vs recording-time semantics. Database, schema, English questions and private reference artifacts are unchanged. All 70 reference scenarios were replayed, with 834,860 Gold occurrences matched.

The model archive is `CommerceFlow_R23_4_Model_Inputs.zip` (3,391,850 bytes, SHA-256 `266be1de96ef01a322f45520609c28b520f039c3f4634531e69546f59af892a0`). Obtain the exact ZIP separately from the dataset owner; do not substitute R21.1 or infer that the archive is present here. Verify all member hashes in `release.json` before use. No evaluator-only files, reference SQL, Gold, or affected-query mapping are public. R23.3 remains unchanged.

The research-server experiment launcher must bind the new dictionary hash and archive explicitly. Do not reuse R23.3 DD-dependent caches; do not change the method or scorer.
