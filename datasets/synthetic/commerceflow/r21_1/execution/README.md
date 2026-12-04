# CommerceFlow R21.1 guarded execution

This launcher prepares an isolated experiment snapshot and checks its provenance before invoking the unchanged NL2EventLog 1.2.0 package. It does not construct an EEG or call a model during `prepare` or `verify`.

The evaluator bundle remains a separately supplied private file. The release commit must contain its exact name, byte count, SHA-256, and `external_user_supplied` / `evaluator_only` / `model_input: false` registration. The launcher never searches for, downloads, or substitutes an evaluator bundle. This is the specific CommerceFlow release exception recorded in the repository's input-provenance instructions.

Use this launcher for new experiments instead of the `build_actual_eeg_r21.sh` contained in the preserved benchmark ZIP. That historical shell does not enforce the current Git provenance checks.

## Prepare once

Use `execution/runner.py` from the current release commit. The executing file must match the runner stored in the fetched commit; an older local launcher is rejected.

```sh
python datasets/synthetic/commerceflow/r21_1/execution/runner.py prepare \
  --run-root /work/commerceflow-r211-run \
  --evaluator-bundle /private/CommerceFlow_Benchmark_R21_1.zip
```

The run directory must not exist. The command fetches `refs/heads/main` once from the fixed production repository into a new local Git object store. It does not modify an existing checkout or an active experiment. It pins the full commit SHA and materializes the selected source files from that commit.

A successful preparation checks:

- Exact Git blobs for the release, public model ZIP, public questions, repository instructions, launcher, and complete `method/package` tree.
- Public archive hashes and the explicitly supplied private archive against the same-commit release pin.
- ZIP member inventories and internal SHA-256 checksums, with traversal, duplicate-file, and symlink rejection.
- Matching public/evaluator DB and DD bytes for all four levels; SQLite integrity, foreign keys, table and column counts; DD/schema agreement; and the evaluator's independently stored `schema.sql` against the physical DB.
- The 120 public English requests across 70 scenarios: 70 EE, 25 EI, and 25 IE.
- Exactly 16, 36, 60, and 120 eligible requests at L05, L10, L15, and L20, totaling 232 request-level conditions.
- The per-level evaluator QIDs and database hashes, each reference SQL binding, and the Gold log and witness file hashes registered for each eligible condition.

These are input and reference checks. A preparation `READY` status does not constitute a model result or independent human semantic sign-off.

The original `4854e9534bfffcd5b68d51746c1688025e92eafb` publication lacks the required external evaluator pin and execution registration. Preparing that release is blocked before inference. A subsequent release must register the private bundle and launcher before this workflow can pass.

## Verify or resume the same experiment

```sh
python datasets/synthetic/commerceflow/r21_1/execution/runner.py verify \
  --run-root /work/commerceflow-r211-run
```

Verification uses the original pinned Git objects and snapshot, with no remote fetch. It rebinds every selected source file to the required Git trees, the model files to the pinned model ZIP, and evaluator files to the registered private ZIP. It recalculates the structural and question/reference checks. Editing the local input manifest or recomputing a local inventory cannot admit changed inputs.

Keep the snapshot at its recorded location. Use a new `prepare` invocation for a new experiment or input release. To resume an older experiment after the repository changes, use its preserved `source/datasets/synthetic/commerceflow/r21_1/execution/runner.py`; its identity must still match that experiment's manifest.

## Build an EEG

Install the unchanged package's locked runtime dependencies in the Python environment used to invoke this launcher. The frozen method targets CPython 3.13. The launcher's input checks alone do not verify provider availability, embedding weights, or the installed dependency environment.

Both provider and exact model ID are required. Providers are `anthropic`, `openai`, or `local`; there is no implicit provider or model choice. The following placeholders must be replaced with the intended local model identifier.

```sh
python datasets/synthetic/commerceflow/r21_1/execution/runner.py build \
  --run-root /work/commerceflow-r211-run \
  --level L20 --provider local --model YOUR_EXACT_BUILDER_MODEL_ID \
  --output /work/commerceflow-r211-run/outputs/eeg-local
```

Every build first revalidates the prepared snapshot. It then invokes the pinned package using the same Python executable and a package-specific `PYTHONPATH`. It supplies only the model database and dictionary, the explicit provider/model, a new output directory, and a fresh private cache directory. An unrelated global EEG cache cannot be reused silently. The frozen method's default builder configuration is preserved.

The completed build must produce `eeg.json`, `index.sqlite`, and `snapshot.json`. The launcher adds `builder_provenance.json` containing the original build commit, provider/model, builder code/prompt/configuration/dependency identities, graph/index/snapshot byte hashes, and the realized configuration hash.

## Extract a registered request

```sh
python datasets/synthetic/commerceflow/r21_1/execution/runner.py extract \
  --run-root /work/commerceflow-r211-run \
  --level L20 --qid CF012-EE \
  --eeg /work/commerceflow-r211-run/outputs/eeg-local \
  --provider local --model YOUR_EXACT_INTERPRETER_MODEL_ID \
  --output /work/commerceflow-r211-run/outputs/CF012-EE-local
```

The QID must match `CFddd-EE`, `CFddd-EI`, or `CFddd-IE` and be eligible at the selected level. The launcher resolves it to the registered English question and passes only that text through `--question`. It does not send QID metadata, reference paths, evaluator manifests, reference EEGs, answers, or source witnesses to the method.

EEG reuse requires a verifiable builder receipt, exact DB/DD binding, matching builder source/prompt/configuration/dependency identities, and intact graph, index, and snapshot artifacts. An EEG with missing provenance is rejected. Its recorded `built_from_commit` remains the original commit. A later documentation-only release may reuse it when all substantive input and builder identities still match; commit-string equality alone is not required. The interpreter model may differ from the builder model.

All output directories must be new and located below the prepared run's `outputs/` directory. A saved EEG from another verified run may be supplied through `--eeg` if the reuse checks pass.

## Snapshot and receipts

| Location | Purpose |
|---|---|
| `input_manifest.json` | Preparation status, immutable commit and Git identities, actual paths, input hashes, validation summary, and runtime identity |
| `repository.git/` | The local object store from the single remote fetch |
| `source/` | Selected files materialized from the pinned commit, including the unchanged method and matching launcher |
| `model/` | Four DB/DD pairs and a verified copy of the public questions |
| `evaluator_archive/` | The explicitly supplied ZIP copied after matching the private release pin |
| `evaluator/` | Private evaluator references, schemas, logs, witnesses, and review materials |
| `cache/` | A fresh construction cache for each build action |
| `outputs/` | New EEGs and extraction results |
| `actions/` | Verification/action receipts and subprocess stdout/stderr logs |

Preparation failures after creation of the run directory persist a `BLOCKED` manifest. Build/extract guards persist an action receipt with `inference_started: false`. After a method process is launched, its logs, return code, terminal status, and failure state are retained; model/API usage must be read from the method's actual receipts. Existing snapshots and output directories are never overwritten. Exit code 2 indicates a blocked or failed launcher operation. A completed extraction may carry an unresolved/rejected method outcome, which remains recorded in its receipt.

The evaluator archive and extracted evaluator directory are never supplied as model input paths. The launcher does not publish them, score new model outputs, or start additional experiments automatically.

## Offline regression checks

Run from this directory:

```sh
python -m unittest -v test_runner
```

The tests construct small SQLite/ZIP fixtures and a temporary local Git repository. Only test code substitutes that local repository for the fixed production fetch. Production commands expose no alternative remote option. Tests call no model, read no provider credentials, and do not use the real evaluator Gold content.

Covered guards include valid preparation/resumption without a new fetch, stale DBs, wrong DDs, mixed commits, unavailable remote main, missing evaluator registration, missing or wrong external ZIPs, missing builder provenance, stale EEG artifacts, unregistered QIDs, an older launcher, edited validation metadata, and a changed DD with a recomputed local inventory. A separate positive test verifies EEG reuse after an actual documentation-only Git commit.
