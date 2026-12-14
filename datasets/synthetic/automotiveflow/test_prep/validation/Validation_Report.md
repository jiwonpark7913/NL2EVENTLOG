# AutomotiveFlow v4.3 Validation Report

**Official Self-Match PASS for v6 and v7.** The Reduced-50 evaluation configuration is frozen for 100 requests across 60 scenarios.

| Evaluator | Physical Exact | Physical Micro F1 | Physical Macro F1 | Joint Exact | Joint Micro F1 | Joint Macro F1 | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Frozen v6 | 100/100 | 1.0000 | 1.0000 | 100/100 | 1.0000 | 1.0000 | 523,131 | 0 | 0 |
| Frozen v7 | 100/100 | 1.0000 | 1.0000 | 100/100 | 1.0000 | 1.0000 | 523,131 | 0 | 0 |

The v3 Gold Definition supplied the scoring reference. The v6-compatible Witness Registry v2 supplied the submitted SQL and rows. Both runs completed with zero timeouts, evaluation errors and unresolved Activity. The [official configuration](../evaluator/official_evaluation_config.json) pins both roles, evaluator commits, public SQL files and official receipt hashes.

The original v3 Gold multisets and the before/after seven-column Witness multisets matched for all 100 requests. All 60 scenario Witness replays matched. Changes in 194 branches were confined to Activity output using source-code CASE expressions. All 100 public Gold CSVs match their original Reference SQL exports byte for byte. The 18 composite-key requests with different public and native Case Key serializations match under the registered key encoding.

The [Self-Match history](Self_Match_History.json) records the two earlier v6 Physical Exact results of 31/100 and their distinct scoring configurations. [Human Review](Human_Review.html) shows the final Witness and request-level Gold previews.
