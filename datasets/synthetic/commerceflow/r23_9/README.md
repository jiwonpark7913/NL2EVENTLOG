# CommerceFlow R23.9 — Attribution candidate (L23)

**Technical dataset validation passed; independent semantic review and Native integration remain pending. Not production-ready.**

Additive candidate based on [R23.8](../r23_8/README.md). Five requests were revised to align with the supported single-case-per-occurrence scope. DB, DD, DDL and constraints are byte-identical to R23.8. The cohort remains 120 requests / 70 scenarios (75 EE, 25 EI, 20 IE). Use the CSV `query_type` column rather than ID suffixes for mode analysis.

The model-only ZIP `CommerceFlow_R23_9_Attribution_Candidate_Model_Inputs.zip` (3,374,305 bytes; SHA-256 `7055c4cbbfac2593fc1c398a729a65aa44fcd4f2f75a3d4cd47f7b411c8d3356`) is distributed separately. **SQLite and ZIP binaries are not included in this Git directory.** Verify all member hashes before use. The matching private evaluator is distributed separately; do not expose evaluation artifacts to models. No Method or scorer change. Complete independent semantic and Native integration checks before official evaluation.
