# AirlineFlow — L15 — testdata

**Dataset design frozen (owner approved), revision `testdata-50-v2`.**

| Database | Domain | Tables | Columns | Rows | Requests |
|---|---|---:|---:|---:|---:|
| AirlineFlow | Airline operations | 15 | 125 | 80,077 | 50 |

50 EE requests, 36 scenarios, 29 event definitions, 9 case types. Gold: 64,550 scenario rows; 74,275 request-weighted rows.

- `model_inputs/`: SQLite, descriptive DD, schema and requests. Give only these inputs to methods; pass only the request text to the LLM.
- `gold/`: evaluator-only scenario event logs, reference and witness SQL, occurrence witnesses, request mapping and ED statistics.
- `validation/`: human review HTML, DD wording audit and validation records. Never expose to models.
- `release.json` and `SHA256SUMS.txt`: provenance and checksums.

Four DD descriptions were reworded without changing business meaning, code mappings, timestamp semantics, or the source schema. Requests and Gold are unchanged from the EE50 v2 package. All 36 Gold and witness SQLs replayed against the pinned database. Three other descriptions containing “actual” are retained verbatim, including the movement-code definitions.

All 36 Gold and witness multisets matched the official server v1 evaluator archive (SHA-256 verified). Frozen production evaluator integration is pending; `production_ready` remains false. Dataset design approval is separate from evaluation readiness.
