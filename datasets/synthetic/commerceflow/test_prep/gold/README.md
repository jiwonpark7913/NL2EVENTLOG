# CommerceFlow R23.9 L23 final Gold event logs

70 scenario-level Gold CSVs, mapped to 120 requests through `request_gold_index.csv`. Each log contains only `case_id,activity,timestamp`. Files preserve the exact bytes from the frozen staged evaluator. Scenario-level rows: 878,959; request-weighted rows: 1,368,198.

These are evaluation-only answers. Do not expose this directory to any model or include it in model inputs, retrieval indexes, or worker file allowlists. Reference SQL, witnesses, EEG, PI, ESpec and private evaluator are not included.

From this directory, run `sha256sum -c SHA256SUMS.txt`. The separate model-input checksum manifest remains unchanged.
