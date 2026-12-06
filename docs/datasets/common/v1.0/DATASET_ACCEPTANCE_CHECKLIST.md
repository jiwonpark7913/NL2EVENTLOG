# Dataset Acceptance Checklist v1.0

Complete D01–D16 as defined in DATASET_CONSTRUCTION_PROTOCOL.md and A01–A08 below. For each item record PASS, FAIL or NOT APPLICABLE (with justification), actual evidence, version, owner, reviewer and resolution. Missing evidence is FAIL, not PASS. Keep dataset-specific results private.

| ID | Additional acceptance test |
|---|---|
| A01 | Verify all 100 NL requests: semantic EE/EI/IE, reasonably inferable implicit concepts, scope equivalence and reference alignment. |
| A02 | Profile actual 1:N and optional links, business/system/composite identities, distinct ET partitions and coincidental equality. |
| A03 | Verify occurrence identity, multiset, same-time distinct occurrences, repetition, retry/rework and join fanout. |
| A04 | Separately report activity count, event-source and required tables, logical/physical depth, role and scope complexity; maintain meaningful multi-source depth. |
| A05 | Review ID, cardinality, timestamps, durations, traces, process variants, NULL and status distributions; ensure realistic incomplete and exceptional work. |
| A06 | Separate technical, business semantic, NL, reference equivalence, cross-review and final human approval. SQL/Python agreement alone is insufficient. |
| A07 | Classify defects, respect dataset/method boundary and retain valid business scenarios regardless of method limitations. |
| A08 | Integrate D/A evidence, meet exact cohort and activity targets, document justified required-table deviations, resolve all major defects before final cross-review. |

Final release requires independent reciprocal review and user approval. A technical candidate may be NO-GO; label unverified criteria accurately.
