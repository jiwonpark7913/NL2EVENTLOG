# DATASET_ACCEPTANCE_CHECKLIST

Source snapshot: adf57e49b2e31f9430ac6598c4e5eed3e4e610d5. Current scope: published text audit only. **FAIL means required acceptance evidence is missing or the criterion is unmet; it does not imply a proven underlying data defect.** NOT APPLICABLE requires a written justification. No criterion below is certified by the partial static audit.

| Criterion | Status | Required evidence / present limitation |
|---|---|---|
| D01 Business Realism | FAIL | Workflow model, actual exception and incomplete-flow distributions, business review missing |
| D02 Schema Design | FAIL | Public 23-table DDL visible; new domain design and DB/DDL consistency unverified |
| D03 Entity Identity | FAIL | PK/UK/FK and realized 1:N checks, identity and partition equivalence required |
| D04 Event Semantics | FAIL | Occurrence-level source ledger and event predicates missing |
| D05 Temporal Semantics | FAIL | Actual/planned/recorded/received meanings and observed ordering/precision unverified |
| D06 Relationship Semantics | FAIL | Conditional role and valid case-path witnesses required |
| D07 Data Dictionary | FAIL | 23 tables/211 column descriptions observed; actual simulator and DB semantic agreement unverified |
| D08 Process Variation | FAIL | Realized failures, retries, cancellation, partial completion, rework and variants unverified |
| D09 Case Granularity | FAIL | Independent case interpretation, identity and trace diagnostics required |
| D10 Knowledge Diversity | FAIL | Private dependency matrix and sensitivity analysis missing |
| D11 Scenario Diversity | FAIL | 70 scenario-ID prefixes observed; final 60 independently authored and validated scenarios required |
| D12 Event Volume Balance | FAIL | Gold distribution and trace-size concentration missing |
| D13 Difficulty Balance | FAIL | Final activity distribution, required/source table counts and separate depth/role/scope metrics missing |
| D14 Reference Integrity | FAIL | Reference, Gold, independent occurrence witnesses and SQL/Python comparison missing |
| D15 Evaluation Independence | FAIL | New holdout provenance and model/evaluator isolation evidence missing |
| D16 Reproducibility | FAIL | Exact model archive, private evaluator package, simulator, config and verified hashes required |
| A01 NL semantics | FAIL | All 100 requests need independent EE/EI/IE and reference agreement review; current 120 labels only structurally checked |
| A02 Identity/cardinality | FAIL | Realized order-item, payment-attempt, shipment-item and return-item distributions; distinguish data coincidence from semantic identity |
| A03 Occurrence multiset | FAIL | Same-time distinct event witnesses, fanout tests, complete occurrence-level SQL/independent comparison |
| A04 Complexity | FAIL | Independent counts and meaningful depth 3–4 and multi-source coverage, no artificial joins |
| A05 Simulation realism | FAIL | ID, duration, trace, variation, status, NULL and actual exception distributions |
| A06 Independent semantic validation | FAIL | Technical/business/NL/reference-equivalence/cross-review/human evidence separately recorded |
| A07 Dataset-method boundary | FAIL | New release defect register and change audit required; current QA changes no method or scorer |
| A08 Final regression | FAIL | Target size 100/60 and 60/20/20 not met; all D/A criteria and approval outstanding |

Technical validation: incomplete. Business semantic validation: incomplete. Natural language validation: incomplete. Reference equivalence: incomplete. Cross-review: not performed. Final human approval: not obtained. Overall: NO-GO.

For every new candidate, record criterion ID, status, version/commit, verification procedure, actual result, private evidence path/hash, owner, independent reviewer and resolution. Do not convert missing evidence into PASS. Keep detailed evaluator evidence out of the public repository.
