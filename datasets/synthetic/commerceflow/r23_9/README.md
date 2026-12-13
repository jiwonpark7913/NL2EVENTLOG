# CommerceFlow R23.9 — Attribution candidate (L23)

**Technical dataset validation passed; independent semantic review and Native integration remain pending. Not production-ready.**

Additive candidate based on [R23.8](https://github.com/jiwonpark7913/NL2EVENTLOG/tree/e0e6d78b86ed851538285aa9d8d6dc002597d3d6/datasets/synthetic/commerceflow/r23_8). Five requests were revised to align with the supported single-case-per-occurrence scope. DB, DDL and constraints are byte-identical to R23.8. The current DD is revision R23.9-DD-neutral-v1 (eight description-only changes). The cohort remains 120 requests / 70 scenarios (75 EE, 25 EI, 20 IE). Use the CSV `query_type` column rather than ID suffixes for mode analysis.

The model-only ZIP `CommerceFlow_R23_9_Attribution_Candidate_Model_Inputs.zip` (3,374,305 bytes; SHA-256 `7055c4cbbfac2593fc1c398a729a65aa44fcd4f2f75a3d4cd47f7b411c8d3356`) is distributed separately. **SQLite and ZIP binaries are not included in this Git directory.** Verify the original ZIP hash and its original members against the historical manifest. Then replace only the DD with the current GitHub JSON and verify the current SHA256SUMS.txt. The original ZIP does not contain the revised DD. The matching private evaluator is distributed separately; do not expose evaluation artifacts to models. No Method or scorer change. Complete independent semantic and Native integration checks before official evaluation.

## Dictionary revision

[Eight exact description changes](DD_CHANGES.json) remove explicit extraction guidance while retaining code meanings and schema declarations. The DB, requests and reference specification are unchanged by this edit. Structural JSON comparison passed; independent semantic review, database/reference replay, and Native integration have not been rerun. Rebuild DD-dependent EEGs before new evaluation.
