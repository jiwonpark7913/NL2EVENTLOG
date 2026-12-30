# CommerceFlow R23.9 L23 — reference event logs

The Gold directory contains 70 scenario-level CSVs, mapped to 120 requests through [request_gold_index.csv](request_gold_index.csv). Each log contains three columns: `case_id`, `activity`, and `timestamp`.

| Requests | Distinct scenarios | Scenario-level event rows | Request-weighted event rows |
|---:|---:|---:|---:|
| 120 | 70 | 878,959 | 1,368,198 |

Gold files are evaluator-only inputs, not extraction model inputs. Reference SQL, witnesses, EEG, PI, ESpec, and the private evaluator are not included in this directory.

[File checksums](SHA256SUMS.txt).
