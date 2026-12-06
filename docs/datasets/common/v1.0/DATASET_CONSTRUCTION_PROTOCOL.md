# Common Dataset Construction Protocol v1.0

Status: frozen construction standard, not dataset acceptance. Applies equally to CommerceFlow-Test and AutomotiveFlow. Build an independent benchmark; use prior designs and audit lessons, not prior data, questions, references, gold or method results. Preserve older releases.

| ID | Design and acceptance evidence |
|---|---|
| D01 | Business realism: describe workflows and row units; inspect realized operational states and exceptions. |
| D02 | Schema: justified master/transaction, header/line, history, PK/FK/UK, optional and role-specific relations; verify DB/DDL. |
| D03 | Entity identity: document business/system/composite keys, actual cardinalities and distinct case partitions. |
| D04 | Event semantics: distinguish occurrence from current state; preserve repeated occurrences and source identities. |
| D05 | Temporal semantics: distinguish actual, planned, estimated, posted, recorded and received times; validate chronology, precision and NULLs. |
| D06 | Relationships: document business roles, direction, conditions and scope; validate case paths. |
| D07 | Dictionary: neutral database/table/column descriptions validated against DDL, generator and source evidence. |
| D08 | Variation: generate realistic failures, cancellation, retries, rework, split/partial and unfinished work; inspect realized distributions. |
| D09 | Case granularity: justify case notion and scope, inspect partitions, trace lengths, variants and durations. |
| D10 | Knowledge diversity: measure Activity, normalized ED, ET, Case Notion, Timestamp, Relationship/Role, Join Path, Source Table dependencies. |
| D11 | Scenario diversity: independently author 60 distinct semantic scenarios, not paraphrases; inspect pairwise similarity. |
| D12 | Event volume: report case count, gold count, median/P95/max trace and variant distribution; avoid concentration without arbitrary deletion or case splitting. |
| D13 | Difficulty: distinguish activity, source/required tables, logical/physical depth, role and scope complexity. |
| D14 | Reference integrity: independently interpret requests; compare full occurrence-level multisets using SQL and a separate ledger/Python route. |
| D15 | Independence: separate model/evaluator inputs and freeze before official evaluation; do not optimize using method outcomes. |
| D16 | Reproducibility: pin code, seed, configuration, artifact hashes, manifest and validation evidence. |

Target approximately 50,000 source rows; 30–40 tables are recommended, not mandatory. Design business coverage before choosing scenarios. Exactly 100 requests and 60 scenarios: EE 60, EI 20, IE 20. Activity buckets 3–4/5–7/8–10/11+ require 20/40/25/15 requests and 12/24/15/9 scenarios. Count distinct activity meanings, not repetitions. Required-table targets 1/2/3–4/5–6/7+ are 0/10/45/30/15 percent; business validity takes precedence. Include meaningful depth 3–4 and multi-source workflows; never add irrelevant joins.

Measure dependencies with query, scenario and gold-volume weighting; report CV, Gini, max-to-median, top-3/top-5, co-occurrence and similarity. Distinguish event-only loss from hypothetical whole-request failure. No arbitrary per-element caps or balancing of real occurrence frequencies. Review trace and gold concentration, and record justified deviations.

Generate business occurrences and persist relational representations; retain private source ledger. Validate technical, business semantic, natural language, reference equivalence, cross-review and human approval separately. A builder fixes its own findings; the other builder independently interprets DB/DD/questions before seeing references, then compares and retests. Common protocol changes apply to both datasets. No official freeze until independent review and user approval.
