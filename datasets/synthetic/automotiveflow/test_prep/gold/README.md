# AutomotiveFlow v4.3 — reference event logs

The Gold directory contains AF001.csv through AF100.csv, with three columns: `case_id`, `activity`, and `timestamp`.

| Requests | Distinct scenarios | Scenario-level event rows | Request-weighted event rows |
|---:|---:|---:|---:|
| 100 | 60 | 313,298 | 523,131 |

Requests belonging to the same reference scenario may share reference event logs. Preserve duplicate triples and complete case keys.

Gold files are evaluator-only inputs, not extraction model inputs. See the [Gold release manifest](gold_release.json), [checksums](SHA256SUMS.txt), and [evaluation configuration](../evaluator/official_evaluation_config.json).
