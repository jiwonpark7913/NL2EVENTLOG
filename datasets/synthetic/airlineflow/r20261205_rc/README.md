# AirlineFlow R20261205 — Release Candidate

**Data Builder audit candidate; experiment integration NOT VERIFIED.** The public input files in this directory reuse exact original Git blobs (SQLite, standard DD, DDL and question text). No database, request text or Gold occurrence has been changed.

The registered dataset has 12 pilot and 60 test requests (108 database/request conditions). The 57-request L15 main cohort excludes the three II variants only; the complete registry remains available. Use one dictionary edition only. Send only the English request text, not its ID or evaluation metadata, to the model.

The audit reads actual SQLite record pages and independently evaluates the reference SELECT/JOIN/UNION ALL grammar. All 72 unique requests replayed exactly (514,324 event occurrences), and all four DB raw SHA-256 identities and shared nested records matched. This is an independent relational replay, not a new SQLite-engine or Native Compiler execution.

**Do not use the old gold/Qxx/dfg.json files.** All 72 have old case/event counts. Current activity DFGs were recomputed for private delivery; the old historical artifacts and source commit are preserved. A separate evaluator export on the research server must run the full SQLite checks and regenerate both activity-level and equal-timestamp-group graphs, source witnesses and normalized references.

Historical Gold/PI/ESpec files already exist in the public repository and in Git history. The new candidate is model-only; this separation does not turn historical answers into a blind benchmark. Do not publish newly generated references or evaluator bundles. Do not send the historical evaluator files to model prompts. Human semantic approval and actual Compiler/scorer/EEG integration are separate gates.

See [release.json](release.json) and [audit_protocol.md](audit_protocol.md).
