# NL2EventLog 1.2.1 execution specification

The source release uses B for EEG Construction, S0(V3) for Process Interpretation, and the approved Partial Execution policy. The runtime accepts public database, dictionary and request inputs. It binds one Case and validated attribution paths, then compiles and validates read-only SQL on one SQLite snapshot. The [release manifest](freeze.json) pins the runtime and its predecessor.

## Timestamp contract

- The compiler preserves the selected source value, SQLite type and available precision. JSON timestamp projections retain exact numeric token text where SQLite JSON scalar decoding would lose precision. Split dates and clocks retain their two source components.
- The compiler orders output by Case, raw Timestamp and Event ID in SQL. The runtime retains that order for homogeneous order-preserving storage encodings, including fixed-width ISO clocks with a common offset and numeric epoch values with a common unit.
- A Case with mixed encodings or offsets can use internal keys derived from raw values and verified clock evidence. A homogeneous named local clock can retain wall-clock order. Comparing that clock with a different representation requires checking for DST gaps and folds before asserting absolute order. The keys affect order only. Exported timestamps and occurrence equality continue to use the stored values.
- EEG and ESpec timezone metadata is optional. The dictionary loader accepts a validated IANA ID or fixed offset in an explicit `timezone` or `time_zone` field, using the most specific valid column, table or dataset scope. An offset embedded in the source timestamp has priority. Free-form definitions and descriptions remain documentary evidence. Missing or invalid metadata stays unknown and does not block extraction.
- The execution receipt records `timestamp_order` in its diagnostics. `source_value_cases` counts cases retaining raw SQL order. `comparison_key_cases` counts cases requiring internal keys. `wall_clock_only_cases` records local ordering without an established absolute timeline. `incomparable_cases` records mixed clock domains, invalid clocks or ambiguous local times that prevent a complete chronological ordering. Process diagnostics omit inferred order for incomparable cases. Equal timestamp ties use deterministic source ordering and carry no causal implication.

## Partial Execution

A provisional Case stops with `unresolved_case_candidate`. Event-local Partial Execution requires a bound Case and scope. The preexisting identity, Activity collision, multiplicity, deduplication, common constraint and retained-event validation rules apply in full. Any published subset has status `partial` and carries the existing omission diagnostics.

## Reusing frozen artifacts

- Reuse an existing EEG and index as a verified `--eeg-snapshot` with matching DB, raw DD, graph/index hashes and graph schema, and retain the original builder identity and configuration. A snapshot may contain legacy timezone prose. Execution ignores it as a timezone ID.
- Use prior model replies in offline reproduction only after each effective role request, model configuration and schema matches its saved request. Build a new interpretation when any such input differs.
- A saved bound PI or ESpec can serve as deterministic extraction input when its Case, Event Definition, dependency and snapshot contracts verify. Compile SQL and revalidate under the new runtime. Prior SQL, rows, scores, error diagnostics and execution-cache keys remain historical receipts under their recorded versions.
- Benchmark registries and evaluator freezes have their own version and provenance. Bind them independently when grading any future execution.

The release gate uses unit tests and the existing offline Method regression suite.
