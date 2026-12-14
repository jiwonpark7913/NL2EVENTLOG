# NL2EventLog

**Understand the Database Once, Extract on Demand**

NL2EventLog extracts case-centric event logs from a relational database and a natural-language process-analysis request. It accompanies the POSTECH master's thesis of the same title by Jiwon Park (2026).

## Method

Given a read-only SQLite database, a general-purpose data dictionary (DD), and one request, the method produces Case ID, Activity and Timestamp with source-occurrence provenance.

| Stage | Purpose | Output |
|---|---|---|
| Understand (once per DB/DD) | Profile the database; identify entity types, event definitions and validated event–entity links | Event Extraction Graph (EEG) |
| Interpret (per request) | Select the intended case, events and links | Process Interpretation (PI) |
| Execute (per request) | Retrieve extraction rules and generate deterministic SQL | Extraction Specification, SQL and event log |

Different case perspectives reuse the same event definitions. Distinct source occurrences are preserved even when their visible case, activity and timestamp coincide.

## Thesis benchmark datasets

AirlineFlow dataset design is frozen in **`testdata`**. AutomotiveFlow v4.3 is frozen under **`test_prep`** with official v6 and v7 Self-Match PASS. CommerceFlow remains under `test_prep` pending final approval.

| Dataset | Domain | Tables | Columns | Rows | Requests | Access |
|---|---|---:|---:|---:|---:|---|
| [AirlineFlow L15](datasets/synthetic/airlineflow/testdata/) | Airline operations | 15 | 125 | 80,077 | 50 | [Public SQLite](datasets/synthetic/airlineflow/testdata/model_inputs/database.sqlite) and inputs |
| [AutomotiveFlow Reduced-50](datasets/synthetic/automotiveflow/test_prep/) | Automotive manufacturing | 41 | 281 | 33,382 | 100 | [Public SQLite](datasets/synthetic/automotiveflow/test_prep/model_facing/database.sqlite), DD, schema and requests |
| [CommerceFlow R23.9](datasets/synthetic/commerceflow/test_prep/) | Commerce and logistics | 23 | 201 | 94,896 | 120 | [Public SQLite](datasets/synthetic/commerceflow/test_prep/databases/L23/database.sqlite), DD, schema and requests |

### Thesis Table 5.2 — Evaluation databases

The table above records the current registered database sizes and request counts for Table 5.2 (AirlineFlow: 50, not the archived 57). AirlineFlow L15's intended final cohort is 50 EE requests across 36 reference scenarios; the dataset design is owner-approved as `testdata-50-v2` (50 EE requests, 36 scenarios). The final release changes only four DD descriptions and retains three other descriptions containing `actual` verbatim. The final release is published under `datasets/synthetic/airlineflow/testdata/` with separated model inputs and Gold. Frozen-evaluator integration remains pending. AutomotiveFlow figures refer to the frozen [v4.3 release](datasets/synthetic/automotiveflow/test_prep/release.json). CommerceFlow figures refer to its registered snapshot and cohort pending final release approval. Update this table if a subsequent frozen release changes these counts. Gold and reference artifacts must remain outside the model input directory and execution context, even when published for reproducibility.

These are simulated operational snapshots. The [dataset catalog and ERDs](datasets/README.md) provide access and validation information. Verify each download against its release manifest. Obtain matching evaluator artifacts separately and follow the dataset’s evaluation requirements.

## Quick start

**Native 1.2.4** is the active release. See [installation and provider setup](method/package/README.md), [execution contract](method/package/EXECUTION_SPEC.md), and [freeze manifest](method/package/freeze.json).

```bash
git clone https://github.com/jiwonpark7913/NL2EVENTLOG.git
cd NL2EVENTLOG/method/package
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pip install .
python -m examples.run runs/logistics
```

The offline example uses scripted responses and requires no API credentials. For a live run, configure the provider and embedding model according to the package README.

```bash
DB=../../datasets/synthetic/airlineflow/testdata/model_inputs/database.sqlite
DD=../../datasets/synthetic/airlineflow/testdata/model_inputs/data_dictionary.json
nl2eventlog build --database "$DB" --dictionary "$DD" --output runs/airline-eeg
nl2eventlog extract --database "$DB" --dictionary "$DD" --eeg runs/airline-eeg \
  --question 'For each checked bag on each flight it travels on, extract its acceptance and loading into the aircraft hold as an event log. Preserve recorded partial traces; do not invent missing events.' \
  --output runs/airline-example
```

The [official AirlineFlow evaluation cohort](datasets/synthetic/airlineflow/testdata/model_inputs/main_questions.jsonl) contains 50 requests. The command above illustrates baggage tracking. For official experiments, follow [input preflight](AGENTS.md) and obtain matching evaluator artifacts first.

## Evaluation

The thesis examines end-to-end extraction and online cost (EQ1), knowledge acquisition and utilization (EQ2-A/B), and error diagnosis and conditional execution fidelity (EQ3). Physical F1 compares source occurrence identity, canonical case identity and occurrence time as multisets; activity label wording does not affect that metric. Failed requests remain in the denominator; partial logs are scored as returned. AutomotiveFlow supports EQ1, EQ2-A and EQ3; the shared-EEG comparison in EQ2-B covers all three databases.

Keep reference SQL, occurrence ledgers, Gold and evaluator metadata outside model inputs. Use the same DB/DD snapshot across compared methods. Historical AirlineFlow answers were public; moving them into old/ does not erase that exposure.

## Repository layout

| Directory | Contents |
|---|---|
| [method/](method/) | Current Native package, prompts, tests and offline example |
| [datasets/](datasets/) | Current thesis datasets, schemas, DDs, requests, ERDs and manifests |
| [old/](old/) | Archived datasets, previous method runtime, tools and workflows |

## Citation

Cite Jiwon Park, *NL2EventLog: Understand the Database Once, Extract on Demand*, master's thesis, POSTECH (2026), and record the exact repository commit and dataset/DD edition. No DOI is asserted here.
