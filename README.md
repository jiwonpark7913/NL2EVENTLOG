# NL2EventLog

**Understand the Database Once, Extract on Demand**

NL2EventLog extracts case-centric event logs from a relational database and a natural-language process-analysis request. It accompanies Jiwon Park's POSTECH master's thesis, *A Method for Extracting Event Logs from Relational Databases Based on Natural Language Requests* (2027).

## Method

Given a read-only SQLite database, a general-purpose data dictionary (DD), and one request, the method produces Case ID, Activity and Timestamp with source-occurrence provenance.

| Stage | Purpose | Output |
|---|---|---|
| Understand (once per DB/DD) | Profile the database; identify entity types, event definitions and validated event–entity links | Event Extraction Graph (EEG) |
| Interpret (per request) | Select the intended case, events and links | Process Interpretation (PI) |
| Execute (per request) | Retrieve extraction rules and generate deterministic SQL | Extraction Specification, SQL and event log |

Different case perspectives reuse the same event definitions. Distinct source occurrences are preserved even when their visible case, activity and timestamp coincide.

## Thesis benchmark datasets

| Dataset | Domain | Tables | Columns | Rows | Requests | Scenarios | EE / EI / IE |
|---|---|---:|---:|---:|---:|---:|---:|
| [AirlineFlow L15](datasets/synthetic/airlineflow/testdata/) | Airline operations | 15 | 125 | 80,077 | 50 | 36 | 50 / 0 / 0 |
| [AutomotiveFlow Reduced-50 (v4.3)](datasets/synthetic/automotiveflow/test_prep/) | Automotive manufacturing | 41 | 281 | 33,382 | 100 | 60 | 75 / 17 / 8 |
| [CommerceFlow R23.9 (L23)](datasets/synthetic/commerceflow/test_prep/) | Commerce and logistics | 23 | 201 | 94,896 | 120 | 70 | 77 / 23 / 20 |

Request types: EE = explicit case and activities; EI = explicit case, implicit activities; IE = implicit case, explicit activities. CommerceFlow contains 77 EE (64%), 23 EI (19%), and 20 IE (17%) requests.

See [detailed dataset characteristics (Thesis Table C.1)](datasets/README.md#dataset-characteristics-table-c1) for the complete comparison of database structure, extraction knowledge, event recording, and request complexity.

These are simulated operational snapshots. See the [dataset catalog](datasets/README.md) for SQLite databases, data dictionaries, requests, ERDs, and reference event logs. Verify each download against its release manifest, and keep Gold and evaluator-only artifacts outside model inputs and retrieval.

## Quick start

**Native 1.2.5.dev9** is the frozen method for the final paper experiments. See the [method freeze](FINAL_NATIVE_METHOD_FREEZE.md) and [installation and provider setup](method/package/README.md).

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

Cite Jiwon Park, *A Method for Extracting Event Logs from Relational Databases Based on Natural Language Requests*, master's thesis, POSTECH (2027), and record the exact repository commit and dataset/DD edition. No DOI is asserted here.
