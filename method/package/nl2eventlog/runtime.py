"""Construct, persist and reuse a database-bound Event Extraction Graph."""

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from nl2eventlog.eeg.evidence_graph_storage import GRAPH_SCHEMA_VERSION
from nl2eventlog.common.artifacts import digest, read, value_digest, write
from nl2eventlog.common.local_semantic_embeddings import local_semantic_encoder
from nl2eventlog.configuration import RUNTIME_SETTINGS, SETTINGS
from nl2eventlog.common.runtime_input_contract import RuntimeInputError, require_public_path, sanitize_dictionary, validate_runtime_graph
from nl2eventlog.common.schema_metadata import database_fingerprint
from nl2eventlog.eeg.eeg_store import EEGStore
from nl2eventlog.eeg.evidence_graph_cache import _file_digest, load_or_build
from nl2eventlog.eeg.evidence_graph_storage import digest_bytes, json_bytes, read_eeg_layers
from nl2eventlog.step1_understand.eeg_configuration import DbuConfig
from nl2eventlog.step2_retrieve_and_interpret.execute_model_roles import ROLES, SCHEMAS

from nl2eventlog.step2_retrieve_and_interpret.representation import CASE_INSTRUCTIONS, EEGViews, INTENT_INSTRUCTIONS
from nl2eventlog.step3_execute.execute_interpretation import complete_interpretation
from nl2eventlog.common.llm_usage import chat_settings
from nl2eventlog.native_policy import require_native_only

METHOD_VERSION = '1.2.5.dev9'
ROOT = Path(__file__).resolve().parent
HAIKU = SETTINGS['default_model']


@dataclass(frozen=True)
class PreparedEEG:
    """A verified graph and index bound to a database snapshot."""

    graph: dict
    index: EEGStore
    identity: dict

    @cached_property
    def stage2_views(self):
        """PURPOSE: Prepare the Pilot's reusable views from the verified EEG.
        INPUT: This prepared snapshot and the configured local semantic encoder.
        OUTPUT: One reusable T3 view, or an error before role inference if its encoder is unavailable.
        """
        encoder, identity = local_semantic_encoder()
        if encoder is None:
            raise RuntimeError(f'T3 requires the local semantic encoder: {identity}')
        return EEGViews(self.graph, encoder)


def release_identity():
    """PURPOSE: Pin shipped runtime source, prompts and role schemas.
    INPUT: Local release tree. OUTPUT: Canonical source and contract digests without credentials.
    """
    source = list(ROOT.rglob('*.py'))
    templates = list((ROOT/'prompts').rglob('*.md'))
    def inventory(files):
        """PURPOSE: Hash shipped files. INPUT: Package paths. OUTPUT: Relative paths mapped to byte digests."""
        return {str(p.relative_to(ROOT)): digest(p) for p in sorted(files)}
    return {'method': METHOD_VERSION, 'source_sha256': value_digest(inventory(source)),
            'prompt_sha256': value_digest(inventory(templates) | {
                 'minimal_intent_appendix': value_digest(INTENT_INSTRUCTIONS),
                 'case_choice_appendix': value_digest(CASE_INSTRUCTIONS),
             }),
            'runtime_settings_sha256': digest(RUNTIME_SETTINGS),
            'schema_sha256': value_digest({role: SCHEMAS[role] for role in ROLES})}


def release_public_path(path):
    """PURPOSE: Check the release's explicit inference boundary before any input read.
    INPUT: Public artifact path. OUTPUT: Resolved path or a rejection of known evaluator assets.
    """
    location = require_public_path(path)
    if ({part.casefold() for part in location.parts} & {'gold', 'evaluator', 'evaluator_only', 'references'}
            or location.name.casefold().startswith(('gold.', 'reference.', 'gold_', 'reference_'))):
        raise RuntimeInputError('Evaluator-only file cannot be a release input')
    return location

def public_identity(database, dictionary):
    """PURPOSE: Bind exact standalone SQLite and Original DD bytes before inference.
    INPUT: Public database and dictionary paths. OUTPUT: Their hashes. Rejects an active WAL.
    """
    database, dictionary = map(release_public_path, (database, dictionary))
    wal = database.with_name(database.name + '-wal')
    if wal.exists() and wal.stat().st_size:
        raise ValueError('Release requests require a standalone immutable SQLite snapshot')
    return {'database_sha256': digest(database), 'dictionary_sha256': digest(dictionary)}


def prepare_eeg(database, dictionary, *, build_client=None, config=None, cache=None, snapshot=None):
    """PURPOSE: Load a verified EEG or use the existing request-independent construction cache.
    INPUT: Public DB/DD paths, optional build client/config and a captured snapshot directory.
    OUTPUT: Graph, checked read-only Index and exact DB/DD/graph/configuration identity.
    """
    database, dictionary = map(release_public_path, (database, dictionary))
    inputs = public_identity(database, dictionary)
    if snapshot is None:
        config = config or DbuConfig(model=HAIKU)
        store = load_or_build(database, dictionary, client=build_client, config=config,
                                 directory=cache)
        location = Path(store.cache_audit['directory'])
        cache_manifest = read(location/'manifest.json')
        graph, _ = read_eeg_layers(location, cache_manifest['artifacts'])
        graph_hash, index_hash = value_digest(graph), digest(store.path)
        origin = store.cache_audit['status']
        construction = cache_manifest.get('construction')
        if (cache_manifest['contract']['database_digest'] != inputs['database_sha256']
                or cache_manifest['contract']['dictionary']['digest'] != digest_bytes(json_bytes(read(dictionary)))):
            raise ValueError('Database or dictionary changed during EEG preparation')
    else:
        directory = release_public_path(snapshot)
        manifest = read(release_public_path(directory/'snapshot.json'))
        graph = read(release_public_path(directory/'eeg.json'))
        index_file = release_public_path(directory/'index.sqlite')
        graph_hash, index_hash = value_digest(graph), digest(index_file)
        if (manifest['eeg_sha256'], manifest['index_sha256']) != (graph_hash, index_hash):
            raise ValueError('EEG or Index differs from its snapshot manifest')
        if any(manifest.get(key, value) != value for key, value in inputs.items()):
            raise ValueError('Snapshot DB/DD hashes differ from supplied inputs')
        store = EEGStore(index_file, manifest.get('index_snapshot_id', graph_hash))
        origin = 'supplied_snapshot'
        construction = manifest.get('construction')
    if graph.get('schema_graph_version') != GRAPH_SCHEMA_VERSION:
        raise ValueError('EEG schema changed; rebuild the snapshot from its source database and dictionary')
    validate_runtime_graph(graph)
    _, dd_audit = sanitize_dictionary(read(dictionary))
    if graph.get('input_contract_audit', {}).get('input_sha256') != dd_audit['input_sha256']:
        raise ValueError('Original DD does not match the EEG construction input')
    if graph.get('database_fingerprint') != database_fingerprint(database):
        raise ValueError('Database does not match the prepared EEG')
    if config is not None and value_digest(graph.get('build_configuration')) != value_digest(vars(config)):
        raise ValueError('EEG construction configuration differs from the requested configuration')
    with store.open(database):
        pass
    identity = {**inputs, 'eeg_sha256': graph_hash, 'index_sha256': index_hash,
                'index_snapshot_id': store.snapshot_id, 'origin': origin, 'construction': construction,
                'database_fingerprint': graph['database_fingerprint'],
                'construction_configuration': graph.get('build_configuration'),
                'construction_configuration_sha256': value_digest(graph.get('build_configuration'))}
    return PreparedEEG(graph, store, identity)


def interpret_prepared(database, question, *, eeg, client, model, encoder=None, top2=False, partial_execution=False):
    """PURPOSE: Apply the registered T3 representation in the public interpretation path.
    INPUT: Request, prepared EEG, model client and optional configured encoder.
    OUTPUT: The frozen Stage 2 receipt and bound PI using both Pilot switches.
    """
    views = eeg.stage2_views if encoder is None else EEGViews(eeg.graph, encoder)
    return views.interpret(database, question, index=eeg.index, client=client, model=model,
                           summary=True, case_context=True, top2=top2, partial_execution=partial_execution)


def _execute_native(database, question, *, eeg, client, model, encoder, partial_execution):
    """PURPOSE: Complete the EEG interpretation and deterministic extraction path.
    INPUT: Verified public request, EEG, client, and the Partial Execution policy.
    OUTPUT: Stage receipt with bound PI and terminal Native outcome.
    """
    result = interpret_prepared(database, question, eeg=eeg, client=client, model=model,
                                encoder=encoder, partial_execution=partial_execution)
    if not isinstance(result, dict):
        raise TypeError('Invalid interpretation receipt')
    interpretation = result['outcome']
    result['process_interpretation'] = interpretation.get('pi')
    outcome = complete_interpretation(database, eeg.index, interpretation,
                                      partial_execution=partial_execution)
    if not isinstance(outcome, dict) or not isinstance(outcome.get('status'), str):
        raise TypeError('Invalid extraction outcome')
    result['outcome'] = outcome
    return result


def _release_result(result, eeg, model, client, started):
    """PURPOSE: Attach the original runtime receipt contract.
    INPUT: Completed result and its input, model and time binding.
    OUTPUT: Terminal status, runtime fingerprint, model settings and prompt fingerprints.
    """
    result['elapsed_seconds'] = perf_counter() - started
    settings = {'id': model, 'chat': chat_settings(model), 'effort': getattr(client, 'effort', None)}
    receipt = {**release_identity(), **eeg.identity, 'model': model, 'model_settings': settings,
               'model_settings_sha256': value_digest(settings),
               'wire_sha256': [value_digest(call['prompt']) for call in result['calls']],
               'terminal_status': result['outcome']['status'], 'extraction_policy': 'native_only'}
    return {**result, 'release': receipt}


def run(database, question, *, eeg, client, model, encoder=None, partial_execution=True,
        fallback=None, directory=None):
    """PURPOSE: Extract through EEG interpretation and deterministic SQL.
    INPUT: Verified public inputs, optional output directory, and legacy fallback setting.
    OUTPUT: Native terminal receipt. Enabled legacy fallback settings fail before any I/O.
    """
    require_native_only(fallback)
    started = perf_counter()
    database = release_public_path(database)
    if not isinstance(question, str) or not question.strip():
        raise ValueError('Original request must be nonempty')
    if eeg.identity['database_fingerprint'] != database_fingerprint(database):
        raise ValueError('Prepared EEG belongs to another database snapshot')
    if eeg.identity['database_sha256'] != _file_digest(database):
        raise ValueError('Prepared EEG database bytes changed')
    destination = Path(directory) if directory is not None else None
    if destination is not None and destination.exists():
        raise FileExistsError(destination)

    native = _execute_native(database, question, eeg=eeg, client=client, model=model,
                             encoder=encoder, partial_execution=partial_execution)
    result = _release_result(native, eeg, model, client, started)
    if destination is not None:
        save_release(result, destination, eeg)
    return result


def save_eeg(eeg, directory):
    """PURPOSE: Copy a prepared EEG and verified Index to a reusable snapshot directory.
    INPUT: Prepared EEG and a new destination. OUTPUT: Snapshot with its identity manifest.
    """
    from shutil import copy2
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    write(directory/'eeg.json', eeg.graph)
    copy2(eeg.index.path, directory/'index.sqlite')
    if digest(directory/'index.sqlite') != eeg.identity['index_sha256']:
        raise ValueError('EEG Index changed before publication')
    write(directory/'snapshot.json', eeg.identity)


def _write_release(result, directory, eeg):
    """PURPOSE: Stage a new standalone result and a reusable verified EEG snapshot.
    INPUT: Completed method receipt, new output directory and prepared public EEG.
    OUTPUT: Manifest, PI, ESpec, validation and verified SQL/CSV for full or partial results.
    """
    from nl2eventlog.__main__ import write_event_artifacts

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    save_eeg(eeg, directory/'eeg')
    outcome = result['outcome']
    write(directory/'process_information.json', outcome.get('pi'))
    write(directory/'extraction_specification.json', outcome.get('es'))
    verification = {'structural': outcome.get('structural'), 'execution_review': outcome.get('execution_review')}
    if partial := outcome.get('partial_interpretation'):
        verification['partial_interpretation'] = partial
    write(directory/'verification.json', verification)
    if outcome['status'] in {'accepted', 'partial'}:
        execution = {'sql': outcome['sql'], 'event_log': outcome['rows']}
        write_event_artifacts(directory, execution, 'event_log.csv')
    write(directory/'receipt.json', result)
    write(directory/'manifest.json', result['release'])


def save_release(result, directory, eeg):
    """PURPOSE: Publish the whole selected result without leaving half-written files.
    INPUT: Terminal receipt, new destination and prepared EEG.
    OUTPUT: Atomic installation into a reserved directory; raises on a write failure or collision.
    """
    directory = Path(directory)
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as temporary:
        staged = Path(temporary) / 'release'
        _write_release(result, staged, eeg)
        directory.mkdir(exist_ok=False)
        try:
            staged.replace(directory)
        except OSError:
            directory.rmdir()
            raise
