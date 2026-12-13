# Shared Data Builder audit protocol

1. Pin release commit and exact raw SHA-256 / Git blob identities; preserve old snapshots. Verify actual SQLite integrity, foreign keys, primary/unique/composite keys, DDL/DD agreement and shared nested rows.
2. Review every table/column description for business meaning, real constraints, time semantics, codes and neutrality. Keep ordinary documentation; remove query-specific extraction instructions only when supported by evidence. Do not rename plausible operational tables merely to make a method fail.
3. Review every request for business purpose, Case granularity, activity scope, temporal semantics, incomplete cases, ambiguity, language alignment and duplicate Gold groups. Distinguish EE/EI/IE/II, registered cohort vs main cohort, and physical JOIN count vs logical relationship depth. Do not select items by a target method's outcome.
4. Separate process diversity (branching, rework, failures, partial traces, terminal states, timing) from extraction difficulty (event sources, roles, competing paths, identity and clocks). Record plausible alternate interpretations and verify that their occurrence multisets differ. No arbitrary unrelated resource-level trace aggregation or fabricated failure events.
5. Independently replay reference SQL and verify source occurrence keys, actual timestamp cells, code conditions and Case paths; preserve identical triples from distinct occurrences. Require verified same-entity key equivalence, reject accidental cross-entity equality. Activity refinement accepted only when request scope permits; explicit distinctions cannot be merged.
6. Normalize reference PI/ESpec facets without modifying the reference semantics. Record query-supported ED and role/path coverage, not exhaustive graph correctness. Keep native expressibility separate from reference consistency; report unsupported or unresolved with denominators intact.
7. Rebuild DFG from the exact Gold multiset. Separate adjacent distinct timestamp activity-pair counts from timestamp-group graphs; no invented within-tie order. Review HTML should show query, used tables, direct PK/FK or join path, original source cells, selected activity carrier, actual clock and Case key values; keep notes per query/level.
8. Freeze public inputs and independently derived private evaluator artifacts with checksums. Preserve historical references but do not expose new ones in the public model input path. Data Builder does not execute the production compiler/scorer, model EEG/index or main evaluation. Integration and human review are explicitly separate.

## Current application status

See `release.json` for the current 50-request technical replay and pending semantic and evaluator integration checks.
