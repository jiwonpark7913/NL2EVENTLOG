# CommerceFlow R21.1 · frozen benchmark

The primary cohort contains 120 English questions over 70 scenarios: EE 70, EI 25 and IE 25. The canonical L20 database contains 20 tables, 190 columns and 90,322 rows. The continuation adds a guarded execution entrypoint and aggregate verification evidence. It does not change the frozen databases, dictionaries, questions, Gold logs or witnesses.

## Public artifacts

| Artifact | Intended use |
| --- | --- |
| [Model inputs](CommerceFlow_R21_1_Model_Inputs.zip) | Four physical SQLite databases and their matching JSON dictionaries. These are the only Stage 1 inputs. |
| [Public questions](CommerceFlow_R21_Queries_Only.csv) | Select a request by its variant ID; pass only its English `query` text to a method. IDs and elicitation modes are experiment metadata. |
| [Release manifest](release.json) | Archive sizes and SHA-256 digests, database/dictionary identities, and the exact external evaluator archive pin. |
| [Guarded execution guide](execution/README.md) | Prepare and revalidate an isolated experiment snapshot before any model inference. |
| [Offline verification summary](offline_verification_summary.json) | Aggregate results from reopening the delivered archive and rerunning reference and scorer checks. |

## External evaluator package

The evaluator materials remain in the previously delivered `CommerceFlow_Benchmark_R21_1.zip`; its contents are not published here. The expected archive is 90,151,962 bytes with SHA-256 `81599d8c420e07e5b3838c99748f8169db6c3629ea514c22c4b057d191922359`.

Provide that exact local archive explicitly to `execution/runner.py prepare --evaluator-bundle /absolute/path/CommerceFlow_Benchmark_R21_1.zip`. The runner obtains the archive identity from the same pinned Git commit as the model inputs, questions and method package. It rejects a missing pin, missing file or mismatching bytes and never substitutes another evaluator. The dataset-specific external distribution rule is recorded in the repository's `AGENTS.md`.

The isolated evaluator directory is used only for validation and scoring. It contains reference specifications, SQL, event logs, source witnesses, manifests and review material. Its reference EEG is not a model-generated EEG. Only the model database, approved dictionary, verified model-built EEG and selected English question are passed to the method, as appropriate for the stage.

## Cohorts and denominators

| Scope | Conditions |
| --- | ---: |
| Primary L05 | 16 requests |
| Primary L10 | 36 requests |
| Primary L15 | 60 requests |
| Primary L20 | 120 requests |
| All eligible primary request/level pairs | 232 |
| Reference replay, including Supplement | 188 scenario/level pairs over 94 scenarios |

Several request variants share one scenario Gold. Consequently, 232 primary request/level conditions and 188 scenario/level reference checks are different denominators. The 24 Supplement scenarios and observation-time robustness fixture have separate reporting roles.

## New experiment entrypoint

Use the guarded `prepare`, `verify`, `build` and `extract` commands in [the execution guide](execution/README.md). `prepare` fetches remote `main` once and pins a full commit. Later actions revalidate that snapshot without updating its inputs. Provider and model identifiers must be explicit for inference.

The historical `build_actual_eeg_r21.sh` inside the immutable delivery checks local checksums only. Use the guarded entrypoint for new experiments so the repository's remote, provenance and isolation requirements are enforced. The frozen NL2EventLog 1.2.0 method implementation is unchanged.

## Verification status

Offline replay reproduces all 188 reference conditions and 2,382,841 event occurrences. All 1,652 checksum-listed files match before and after verification. Four rebuilt evaluator manifests are byte-identical to the frozen references, and nine production scorer controls pass. The exact aggregate results and limitations are in `offline_verification_summary.json`.

These are release and scorer checks, not model-performance results. No model-specific EEG construction or comparative experiment was performed in this continuation. Independent human semantic sign-off is not recorded. The generic physical/event-log scorer accepts the packaged CommerceFlow manifests; full native CommerceFlow EEG/PI component scoring still needs a dedicated adapter and is not established by these checks.
