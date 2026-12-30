# AirlineFlow — L15

Synthetic airline operations at a focal airport: flights, turnarounds, ground handling, reservations, passenger segments, baggage, and security screening.

## Dataset statistics

| Tables | Columns | Rows | Requests | Scenarios | EE / EI / IE |
|---:|---:|---:|---:|---:|---:|
| 15 | 125 | 80,077 | 50 | 36 | 50 / 0 / 0 |

The dataset includes 29 event definitions and 9 case types.

## Model-facing inputs

| File | Description |
|---|---|
| [database.sqlite](model_inputs/database.sqlite) | L15 relational database snapshot |
| [data_dictionary.json](model_inputs/data_dictionary.json) | Descriptive data dictionary |
| [schema.sql](model_inputs/schema.sql) | SQLite DDL |
| [requests.csv](model_inputs/requests.csv) | 50 natural-language requests |
| [requests.jsonl](model_inputs/requests.jsonl) | Requests in JSON Lines format |

[Release metadata](release.json) · [File checksums](SHA256SUMS.txt)

See the [schema and ERD (HTML)](validation/Human_Review.html) for the relational schema.

## Reference event logs

The [Gold directory](gold/) contains the reference event logs, reference and witness SQL, occurrence witnesses, request mapping, and event definition statistics. The reference logs contain 64,550 scenario-level event rows and 74,275 request-weighted event rows.

Use only the model-facing database, dictionary, schema, and request text as model inputs. Keep Gold and evaluator-only assets separate from model inputs and retrieval.
