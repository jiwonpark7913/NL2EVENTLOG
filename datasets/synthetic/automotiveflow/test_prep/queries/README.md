# Evaluation requests — v4.3

[CSV](requests.csv) · [JSONL](requests.jsonl) · [Common task instruction](TASK_INSTRUCTION.md)

100 natural-language requests (AF001–AF100), covering 60 distinct reference scenarios. The current adjudicated aggregate classification is EE 75, EI 17, IE 8. EE = explicit case and activities; EI = explicit case, implicit activities; IE = implicit case, explicit activities. Fifty request texts differ from v3; request IDs and reference scenario mappings are unchanged. No per-request class, Gold, witness SQL, or answer mapping is provided here.

Length (whitespace-separated words): 20–73, mean 39.66, median 38.

Pair the current inputs with the [frozen evaluation configuration](../evaluator/official_evaluation_config.json). The prior difficulty aggregates remain in Git history; they are not model inputs. Evaluation status and fingerprints are recorded in [release.json](../release.json). Do not give this documentation or private evaluator files to models.
