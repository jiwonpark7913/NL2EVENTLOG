# Evaluation requests

[CSV](requests.csv) · [JSONL](requests.jsonl) · [Common task instruction](TASK_INSTRUCTION.md)

100 natural-language requests, 60 independent reference scenarios. Design classification: EE 60 (including 20 explicit-case paraphrases), EI 20, IE 20. The test_prep-query-gold-v3 cohort retains earlier wording and scope-diversity revisions and adjusts five requests to enforce single-case-per-occurrence; original design labels are retained pending independent semantic re-review.

EE = explicit case and activities; EI = explicit case, implicit activities; IE = implicit case, explicit activities. No per-request class or answer mapping is provided.

Length (whitespace-separated words): 20–50, mean 33.79, median 33.

The reference-derived difficulty aggregates below are inherited from the pre-revision cohort; activity, source-table, and join-path aggregates must be regenerated from the revised evaluator before final freeze.

## Activity Count

| Value | Scenarios | Requests |
|---|---:|---:|
| 3 | 3 | 5 |
| 4 | 5 | 8 |
| 5 | 2 | 4 |
| 6 | 2 | 2 |
| 7 | 18 | 29 |
| 8 | 4 | 8 |
| 9 | 1 | 2 |
| 10 | 11 | 19 |
| 11 | 5 | 8 |
| 12 | 1 | 2 |
| 14 | 1 | 2 |
| 16 | 2 | 2 |
| 17 | 2 | 4 |
| 18 | 1 | 2 |
| 22 | 1 | 2 |
| 25 | 1 | 1 |

## Event Source Table Count

| Value | Scenarios | Requests |
|---|---:|---:|
| 2 | 8 | 10 |
| 3 | 19 | 33 |
| 4 | 9 | 18 |
| 5 | 12 | 22 |
| 6 | 4 | 5 |
| 7 | 5 | 7 |
| 8 | 2 | 3 |
| 9 | 1 | 2 |

## Logical Depth V1

| Value | Scenarios | Requests |
|---|---:|---:|
| 2 | 13 | 19 |
| 3 | 19 | 33 |
| 4 | 12 | 24 |
| 5 | 8 | 11 |
| 6 | 6 | 10 |
| 7 | 1 | 1 |
| 8 | 1 | 2 |

## Logical Relationship Depth Provisional

| Value | Scenarios | Requests |
|---|---:|---:|
| 1 | 13 | 19 |
| 2 | 19 | 33 |
| 3 | 12 | 24 |
| 4 | 8 | 11 |
| 5 | 6 | 10 |
| 6 | 1 | 1 |
| 7 | 1 | 2 |

## Physical Event Join Depth

| Value | Scenarios | Requests |
|---|---:|---:|
| 1 | 9 | 13 |
| 2 | 23 | 39 |
| 3 | 7 | 14 |
| 4 | 11 | 18 |
| 5 | 7 | 11 |
| 6 | 2 | 3 |
| 7 | 1 | 2 |

## Physical Join Depth Including Population Max

| Value | Scenarios | Requests |
|---|---:|---:|
| 1 | 9 | 13 |
| 2 | 23 | 39 |
| 3 | 7 | 14 |
| 4 | 11 | 18 |
| 5 | 7 | 11 |
| 6 | 2 | 3 |
| 7 | 1 | 2 |

## Relationship Role Count Provisional

| Value | Scenarios | Requests |
|---|---:|---:|
| 1 | 7 | 8 |
| 2 | 15 | 26 |
| 3 | 7 | 13 |
| 4 | 14 | 27 |
| 5 | 7 | 11 |
| 6 | 5 | 7 |
| 7 | 3 | 4 |
| 8 | 1 | 2 |
| 9 | 1 | 2 |

## Required Table Count

| Value | Scenarios | Requests |
|---|---:|---:|
| 2 | 6 | 7 |
| 3 | 10 | 16 |
| 4 | 12 | 22 |
| 5 | 6 | 11 |
| 6 | 12 | 22 |
| 7 | 4 | 7 |
| 8 | 4 | 6 |
| 9 | 4 | 5 |
| 10 | 1 | 2 |
| 11 | 1 | 2 |

## Scope Complexity Provisional

| Value | Scenarios | Requests |
|---|---:|---:|
| all_applicable | 60 | 100 |

These are reference-derived aggregate statistics for documentation only. Do not supply them as model inputs.
