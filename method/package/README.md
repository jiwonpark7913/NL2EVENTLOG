# NL2EventLog

NL2EventLog extracts a case-centric event log from a relational database, a general-purpose data dictionary, and a natural-language process-analysis request. Relational records identify business entities, register occurrences, and record time in different ways. NL2EventLog builds reusable extraction knowledge from these records and binds each request to that knowledge before compiling SQL.

## Method

1. **EEG Construction.** Profile table structure, keys, references, values, and time fields. Identify business Entity Types and their representations, then identify Event Definitions with occurrence predicates and timestamp bindings. Link Events to Entities through validated, role-specific attribution rules. Store the evidence, validation state, and executable paths in an Event Extraction Graph (EEG) and a SQLite index. Reuse the graph across requests on the same database and dictionary snapshot.
2. **Process Interpretation.** The first call receives the request and a deterministic, reusable EEG Summary of business entities, instance grain, events, lifecycle, and roles. The second call keeps every Case and structural scope and adds compact Event and role evidence for selected candidates. The existing BM25, character n-gram and dense ranking with reciprocal rank fusion supplies those candidates. The third call uses the existing detailed Event and attribution renderer for the selected Case and scope. The frozen PI schema and binding policy apply to all requests. A provisional Case ends the request as unresolved. With a verified Case and scope, Partial Execution may publish independently verified Event Definitions and record omitted activities.
3. **Event Log Extraction.** Load the executable dependencies of the bound PI from the canonical EEG index and validate the role-specific assignments against the Case population. Construct an Extraction Specification (ESpec), compile deterministic read-only SQL, and check the resulting source provenance, Case assignments, timestamps, occurrence identity, and multiplicity. An accepted log contains Case ID, Activity, and Timestamp and carries source evidence. Other outcomes carry an explicit execution status.

For a bound PI, Stage 3 emits one record per exact combination of Source Occurrence ID, Case ID, Activity, and raw Timestamp. It checks the candidate rows for conflicting Case, Activity, or Timestamp assignments to an occurrence before consolidation. Different occurrence IDs remain separate with equal Case, Activity, and Timestamp. If equivalent projections carry different provenance, SQL keeps one representative, preferring the longest object-reference payload and breaking ties deterministically. The execution receipt records consolidation counts and a sample of retained ED and source IDs in `occurrence_deduplication`. The ESpec links the retained source to its attribution path. Accepted output has unique source occurrence IDs.

Timestamps retain their source values, types and precision. The runtime retains raw SQL order for homogeneous, chronologically sortable encodings and builds internal comparison keys only when raw order is insufficient. A clock with missing or invalid optional timezone metadata remains eligible for publication. The [execution specification](EXECUTION_SPEC.md) describes the ordering diagnostics and snapshot reuse rules.

## Installation

The hash-locked runtime targets CPython 3.13 on Linux x86-64 with SQLite 3.35 or newer and JSON support. Use SQLite 3.50.2 for the verified environment. Core dependencies include the OpenAI SDK, HTTPX, JSON Schema, Tiktoken, and PyYAML.

```bash
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pip install .
python -m pip check
```

Export the provider variables in [`.env.example`](.env.example) into the shell. The CLI uses native Anthropic structured output by default (`claude-haiku-5-5`, medium effort). Use `--provider openai --model gpt-5-mini-2025-08-07` or `--provider openai --model gpt-4o-mini-2024-07-18` for the corresponding OpenAI configurations. For local inference, start an OpenAI-compatible chat server that supports strict JSON Schema response formats, set `NL2EVENTLOG_LOCAL_BASE_URL` and any required `NL2EVENTLOG_LOCAL_API_KEY`, and pass `--provider local --model <served-model-id>`. The local default endpoint is `http://127.0.0.1:8000/v1`. Provider-assisted examples transmit selected model-facing database and dictionary evidence to the configured endpoint.

Process interpretation requires a CPU embedding environment with Sentence Transformers 5.1.2. The locked model is `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` at revision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`. Prepare the model weights before timing a run.

```bash
python -m pip install --require-hashes -r requirements-embedding.lock
python -c 'from sentence_transformers import SentenceTransformer; SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", revision="e8f8c211226b894fcb81acc59f3b34ba3efd5f42", device="cpu", trust_remote_code=False)'
```

A predownloaded model directory can be supplied with `NL2EL_SEMANTIC_MODEL` and a separate embedding interpreter with `NL2EL_SEMANTIC_PYTHON`. The runtime opens locally available weights. Tiktoken may need to obtain its tokenizer asset on first use. Cache it before running in a disconnected environment.

## Inputs

- A standalone SQLite database with stable tables, keys, and documented business occurrence times. Checkpoint an active WAL before exporting the snapshot.
- A JSON data dictionary with ordinary table and column descriptions, value meanings, key and relationship notes, and timestamp semantics when available. The example uses a table-name map with optional `readable_name`, `definition`, and a `columns` map. The loader also accepts dictionary records nested under `tables` and flat table/column records. See [the example dictionary](examples/dictionary.json).
- A natural-language request describing the analysis and optionally the business entity used as each Case. The runtime supports a single Case type, validated structural scope, and a single in-scope Case assignment per physical occurrence. General ad hoc filtering, attributes for downstream analysis, and process mining itself are outside this extraction interface.

Provide authored reference data to the evaluator after inference. The EEG builder and request interpreter receive model-facing database, dictionary, and request data.

## Quick start

From the repository, run the offline example. It builds a SQLite logistics fixture, constructs an EEG with scripted structured responses, reloads the saved EEG, and extracts dispatch and receipt events for explicit and implicit Case requests. The script uses fixture vectors for the Case ranking and requires no provider credentials or embedding weights.

```bash
python -m examples.run runs/logistics
cat runs/logistics/explicit/event_log.csv
cat runs/logistics/implicit/event_log.csv
```

You can use the generated example database and dictionary with a live provider. Use new output directories.

```bash
nl2eventlog build --database runs/logistics/source.sqlite \
  --dictionary runs/logistics/dictionary.json --output runs/provider-eeg
nl2eventlog extract --database runs/logistics/source.sqlite \
  --dictionary runs/logistics/dictionary.json --eeg runs/provider-eeg \
  --question 'List dispatches and receipts for each depot, assigned to the sender and receiver respectively.' \
  --output runs/provider-request
```

The EEG directory contains `eeg.json`, `index.sqlite`, and `snapshot.json`. A request directory contains the PI, ESpec, validation report, and receipts. Accepted requests also produce `extraction.sql` and `event_log.csv`. The reported status and exit code indicate the result.

### Python interfaces

```python
from nl2eventlog.models import open_client
from nl2eventlog.runtime import prepare_eeg, save_eeg
from nl2eventlog.step2_retrieve_and_interpret.runtime import interpret
from nl2eventlog.step3_execute.compile_event_log_sql import compile_es
from nl2eventlog.step3_execute.extraction import (
    build_extraction_specification, extract, prepare_extraction,
)

db = "runs/logistics/source.sqlite"
dd = "runs/logistics/dictionary.json"
model = "claude-haiku-5-5"

with open_client(model) as client:
    eeg = prepare_eeg(db, dd, build_client=client)
    save_eeg(eeg, "runs/api-eeg")
    eeg = prepare_eeg(db, dd, snapshot="runs/api-eeg")
    stage2 = interpret(db, "Show actual dispatches for each depot.",
                       index=eeg.index, client=client, model=model)

closure = prepare_extraction(db, eeg.index, stage2["outcome"])
if closure["status"] == "ready":
    spec = build_extraction_specification(closure)
    if spec["status"] == "accepted":
        sql = compile_es(spec)
    outcome = extract(db, closure, spec)
else:
    outcome = closure
print(outcome["status"])
```

`nl2eventlog.runtime.run` invokes the same interpretation and extraction interfaces in sequence. `nl2eventlog.evaluation.scoring.evaluate` scores saved predictions independently.

## Evaluation

```bash
python -m nl2eventlog.evaluation --database runs/logistics/source.sqlite \
  --gold runs/logistics/gold.json --predictions runs/logistics/predictions.json \
  --output runs/logistics/scores.json
```

The included evaluator is `nl2eventlog-physical-evaluator-v2` and records `registered-clock-v2` in its scores. Apply the same release to all arms in a cohort. The scorer compares documented clock values at source precision and verifies saved SQL against the raw projected values.

**Gold.** The JSON manifest supplies `database_sha256`, the time zone used for naive timestamps (`timezone`), and a `queries` list with unique `qid` values. Each query specifies `case_table` and `rows` with scalar or composite Case ID, Activity, Timestamp, source table, source record key, timestamp column or clock unit, and occurrence discriminator where applicable. Reference rows are authored independently. Set `allow_empty` for a registered empty answer and `answerable: false` for an unanswerable request. Reference options may pin same-entity alternative keys and timestamp encodings.

**Predictions.** Provide a JSON object with a `receipts` map from Gold QID to the saved `receipt.json` path relative to this manifest. A prediction can also be a terminal result with `status`, `rows`, `sql`, and relevant Case and source metadata. Supply saved projection SQL so the evaluator can reproduce and perturb its timestamps. The evaluator retains registered requests with missing predictions as `not_run`.

**Activity equivalence.** Use one [Activity rubric](nl2eventlog/evaluation/activity_rubric.json) to review candidate label pairs. Compare the business object, action, lifecycle phase, clock semantics, occurrence condition, and granularity in the context of the request and source evidence. Context can support synonyms, abbreviations, and omissions. Identical spelling can still describe a different event. For each reviewed pair, record the raw `gold` and `predicted` labels, `source_table`, `clock`, `occurrence` (use an empty string when there is no discriminator), `verdict`, rubric `reason`, and `justification` in the query’s `activity_reviews`. Optional `carrier_columns` maps source tables to the fields that distinguish business contexts. In that case include the matching `carrier_values` object in each review. Each score receipt lists its candidate pairs. Use independent reviews and retain the adjudication for any disagreements. Missing and insufficient-evidence decisions contribute no confirmed semantic matches.

| Metrics | Matching and denominator |
| --- | --- |
| Extraction Accuracy | Fraction of registered answerable requests whose accepted result exactly matches the Gold multiset of verified physical occurrences. |
| Extraction Precision, Recall, Micro F1, Macro F1 | The physical coordinate consists of canonical typed Case, normalized timestamp, source table, typed source record, clock unit, and occurrence discriminator. Match by multiset intersection. Pool TP, predictions, and Gold for micro P/R/F1. Average request F1 values for macro F1. |
| Event Log Accuracy, Micro F1, Macro F1 | At each verified coordinate, compute maximum one-to-one matching with label multiplicities. Confirm matches on equivalent edges. A log is confirmed exact when extraction is exact and every occurrence has a confirmed semantic match. Compute the possible F1 bound by admitting unresolved edges. |
| EEG Correctness and Coverage | Per axis (Entity Types, Event Definitions, attribution), divide correct generated elements by independently judged elements for Correctness and covered Gold requirements by all reviewed Gold requirements for Coverage. Report unreviewed elements. |
| EEG Recoverability and PI Correctness | Recoverability is the fraction of reviewed requests for which the EEG supplies a valid Case/scope and all required events and attribution. PI Correctness is the fraction of assessed requests with the correct Case, scope, activity, ED and attribution selections. |
| Completion Rate and Wrong Acceptance Rate | Completion is the fraction of registered requests with an accepted output. Wrong Acceptance is the fraction of assessed requests that returned an accepted but confirmed non-exact log, including accepted unanswerable requests. Report the assessment denominator, unresolved accepts, and bounds over the registered cohort. |
| Token Usage, Construction Cost, Request-time Cost, Latency | Token totals and latency use measured run receipts. Construction is recorded once per reused EEG. Report cost in USD from measured request and construction receipts. Missing measurements remain unavailable. |

A failed run retains its Gold count and has zero credited and predicted events. Both-empty occurrence bags yield P/R/F1 of 1, with exactness additionally requiring acceptance and a valid reproducible empty projection. A single empty side yields zero P/R/F1. Physical witnesses require supported scalar text timestamps that can be perturbed in disposable SQLite copies. Split date/time fields, JSON-path clocks, and numeric-only clocks can be emitted by the compiler but lack physical witness credit under this procedure. The score records replay failures and unwitnessed rows. Activity Partition is an auxiliary grouping diagnostic for exact physical results with unambiguous label correspondences.

For the authored AirlineFlow component metrics, pass `--graph <eeg.json>` and include `airlineflow_components: {"root": "<evaluator-bundle-directory>", "freeze": "<freeze.json>", "scale": "<variant>"}` in the Gold manifest. Both paths are relative to that manifest. The bundle supplies the hash-pinned variant, query and PI/ESpec references, and approved component aliases. The evaluator returns unavailable component metrics when no applicable independent references are supplied. A prediction receipt can supply `operations.request_cost`; the prediction manifest may include `construction.cost_usd` and the matching `construction.usage` and `construction.elapsed_seconds`.

## Repository layout and reproducibility

- `nl2eventlog/eeg/` and `step1_understand/` contain graph construction, storage, and indexed lookup.
- `nl2eventlog/step2_retrieve_and_interpret/` and `step3_execute/` contain the request and extraction contracts.
- `nl2eventlog/prompts/`, `configs/`, and `models.py` contain the model-facing instructions, pinned runtime settings, and provider adapters.
- `nl2eventlog/evaluation/` contains the offline evaluator and Activity rubric.
- `examples/` and `tests/` contain a synthetic fixture and regression checks.

Pin the repository revision and check [`freeze.json`](freeze.json) for implementation, prompt, setting, and dependency lock identities. Record the source database and DD bytes, model ID and provider snapshot, the embedding revision, and graph configuration. The EEG and result manifests include data and artifact hashes; the request receipt records model settings, effective role wires and contract hashes. Save the evaluation manifest and rubric digest with the score. Use recorded responses for exact offline replay. Native provider generation can vary across independent repetitions.

A fixed canonical EEG, PI, and database snapshot yield the same SQL and event log under the same compiler settings. Exact ESpec replay also fixes the original request and structured Intent. The `changed_files_sha256` entries identify release files by their paths relative to the workspace root.

```bash
python -m pytest -q
```

## Citation

Cite the version of the implementation used in your study. Bibliographic details for the manuscript will be added when available.
