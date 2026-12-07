# CommerceFlow R23.7 — Scope candidate (L23)

**Technical validation passed; independent semantic review and Native integration remain pending. Not production-ready.**

Additive candidate based on [R23.6](../r23_6/README.md). The dataset retains 23 tables, 94,896 rows, 120 requests and 70 scenarios. Redundant mirrored master timestamps and the redundant refund outcome state were removed (201 columns); no remaining field values or rows changed. Some query wording and explicitness metadata were revised to align with the supported extraction scope. Query IDs are stable opaque identifiers: use the CSV `query_type` column, not the ID suffix, for mode analysis (74 EE / 25 EI / 21 IE).

The model-facing ZIP is distributed separately: `CommerceFlow_R23_7_Scope_Candidate_Model_Inputs.zip` (3,374,321 bytes; SHA-256 `f9806c4b735040663ad99ff55fc95791e3b9d5cf7edc016809fc2f6374060698`). **SQLite and the ZIP binary are not in this Git directory.** Check exact member hashes in release.json before use. Private evaluation files must be delivered separately; use only the matching R23.7 evaluator. Do not reuse earlier DD/DB-dependent EEG or result caches. No Method/scorer changes. Complete independent semantic and Native integration checks before official evaluation.
