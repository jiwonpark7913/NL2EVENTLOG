# Evaluation requests

[CSV](requests.csv) · [JSONL](requests.jsonl) · [Common task instruction](TASK_INSTRUCTION.md)

100 requests, 60 reference scenarios. Length: 20–50 words; median 33, mean 34.0 (whitespace-separated words). Design distribution: EE 60 (including 20 case paraphrases), EI 20, IE 20. These are aggregate design labels, not per-request annotations.

| Activity count | Requests |
|---|---:|
| 3–4 | 17 |
| 5–7 | 35 |
| 8–10 | 29 |
| 11+ | 19 |

| Required tables | Requests |
|---|---:|
| 2 | 7 |
| 3–4 | 38 |
| 5–6 | 33 |
| 7+ | 22 |

| Depth | Logical | Physical join |
|---:|---:|---:|
| 1 | 0 | 13 |
| 2 | 19 | 39 |
| 3 | 33 | 14 |
| 4 | 24 | 18 |
| 5 | 11 | 11 |
| 6 | 10 | 3 |
| 7 | 1 | 2 |
| 8 | 2 | 0 |

| Event source tables | Requests |
|---:|---:|
| 2 | 10 |
| 3 | 33 |
| 4 | 18 |
| 5 | 22 |
| 6 | 5 |
| 7 | 7 |
| 8 | 3 |
| 9 | 2 |

Logical depth is maximum required event-to-case business relationship steps plus one. Physical join depth counts physical joins; required tables include sources and connecting tables. Statistics derived from RC3.8 references; no individual answer mappings are distributed.
