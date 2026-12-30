# AirlineFlow — L15 (historical snapshot)

This directory contains a historical dataset snapshot, not the current thesis benchmark. See [AirlineFlow L15](../testdata/) for the current dataset.

Synthetic airline operations at a focal airport: flights, turnarounds, ground handling, reservations, passenger segments, baggage, and security screening.

| Tables | Columns | Rows | Requests | Reference scenarios | EE / EI / IE |
|---:|---:|---:|---:|---:|---:|
| 15 | 125 | 80,077 | 50 | 36 | 36 / 7 / 7 |

## Entity–relationship diagram

![AirlineFlow L15 schema](erd/ERD_L15.svg)

## Dataset files

- [SQLite database](variants/l15/database.sqlite)
- [Data dictionary](variants/l15/data_dictionary.json)
- [Database schema](variants/l15/schema.sql)
- [Requests CSV](requests.csv) · [Requests JSONL](requests.jsonl)
- [Release manifest](release.json) · [SHA-256 checksums](SHA256SUMS.txt)

Gold and evaluator-only assets are separate from model inputs.
