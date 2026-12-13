# NL2EventLog 1.2.4 execution specification

The source release uses B for EEG Construction, S0(V3) for Process Interpretation, and the approved Partial Execution policy. The runtime accepts public database, dictionary and request inputs. It binds one Case and validated attribution paths, then compiles and validates read-only SQL on one SQLite snapshot. The [release manifest](freeze.json) pins the runtime and its predecessor.

## Timestamp contract

- **Step 1 — EEG construction.** Discover clock candidates using schema types, observed storage formats and public semantic evidence. A bounded format profile can describe the observed data. Schema and documented occurrence evidence can establish a candidate when the format is unrecognized. Source-column validation and the evidence that a clock records an actual business occurrence remain required. The runtime keeps planned, recorded and other independently identified non-occurrence clocks out of business event definitions. A date parser, SQLite calendar conversion, or timezone lookup has no approval role.
- **Step 2 — Process interpretation.** Bind the selected Event Definition to the clock's physical source columns or JSON path and its verified business role. The released role schemas and prompts continue to carry source evidence. Optional presentation format and timezone metadata carry context for ordering without defining physical clock identity. A different source column, JSON path, split encoding or effective epoch unit is a different clock binding.
- **Step 3 — Extraction.** SQL directly projects the selected values and storage types, including split date and clock components. A JSON numeric timestamp is represented by its exact token text so SQLite cannot round it during scalar decoding. Absent required values follow the existing NULL policy.
- **Order.** SQL orders by Case, raw Timestamp and Event ID. The runtime uses this order for homogeneous order-preserving representations, including fixed-width ISO clocks and comparable numeric epochs of the same unit. Mixed representations use internal keys where a common clock domain can be established. A calendar date retains day precision and supplies no midnight instant for mixed comparisons. For an incomparable Case, the log keeps its source order and the process summary omits chronological edges from that Case. Equal-time ties have deterministic order without a causal claim.
- **Timezone.** EEG and ESpec accept optional validated IANA names or fixed offsets in the explicit `timezone` or `time_zone` fields. An embedded offset takes precedence when a value is compared. Free-form descriptions remain documentary evidence. A missing, invalid or ambiguous timezone limits absolute-time comparison. The runtime publishes the original selected values.
- **Temporal evidence.** Optional checks for relations or process order compare supported source clocks internally. They record unavailable or incomparable observations without requiring value normalization for extraction.

The execution receipt records `source_value_cases`, `comparison_key_cases`, `wall_clock_only_cases` and `incomparable_cases` under `timestamp_order`. These counts describe the available ordering basis. They do not change event membership or timestamp values.

## Event keys and validation limits

SQLite checks physical key uniqueness and evaluates attribution joins with the existing column affinity and collation. Key comparison preserves storage type and value. Current ESpecs retain INTEGER and TEXT in the same JSON array format. REAL values that need lossless representation and BLOBs use reversible typed JSON components. Predecessor scalar and legacy text encodings remain readable. Physical occurrence discriminators retain their existing meaning.

The live attribution probe reports a verified data issue when one is observed. A probe stopped by the existing row or SQLite VM step limit records the exhausted resource and leaves that check unverified. A budget-only stop has terminal reason `validation_budget_exhausted`. A required check must complete before a log from that selection can be accepted.

## Native recovery

Native execution can revise the PI using EEG evidence and publish a validated subset under Partial Execution. A terminal Native failure ends the request with diagnostics. The runtime rejects enabled legacy Direct fallback options and unknown Native recovery routes.

## Partial Execution

A provisional Case stops with `unresolved_case_candidate`. Event-local Partial Execution requires a bound Case and scope. The preexisting identity, Activity collision, multiplicity, deduplication, common constraint and retained-event validation rules apply in full. Any published subset has status `partial` and carries the existing omission diagnostics. The error message shows up to ten conflicting occurrences. Structured diagnostics retain all conflicts and the EDs that actually projected each occurrence. For a localized same-Case conflict, the runtime omits implicated EDs and revalidates the retained selection. Cross-Case conflicts and incomplete required validation remain request-level blockers.

## Reusing frozen artifacts

- Reuse an existing EEG and index as a verified `--eeg` with matching DB, raw DD, graph/index hashes and graph schema. The snapshot retains its original builder identity, decisions and coverage. A new build under 1.2.2 can recover candidates omitted by the earlier calendar-conversion checks. The source-code digest separates construction caches across releases.
- Use prior model replies in offline reproduction only after each effective role request, model configuration and schema matches its saved request. Build a new interpretation when any such input differs.
- A saved bound PI or ESpec can serve as deterministic extraction input when its Case, Event Definition, dependency and snapshot contracts verify. Compile SQL and revalidate under the new runtime. Prior SQL, rows, scores, error diagnostics and execution-cache keys remain historical receipts under their recorded versions.
- Bind the same evaluator version across all saved predictions for a cohort. `nl2eventlog-physical-evaluator-v2` uses the same registered-clock comparison for Gold, source-aware predictions, and triples. Replay also checks the original SQL output values and storage types. Keep historical campaign pins with their original scores.

The release gate uses unit tests and the existing offline Method regression suite.
