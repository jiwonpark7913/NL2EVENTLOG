#!/usr/bin/env python3
"""Fail-closed CommerceFlow R21.1 experiment launcher; no inference during prepare/verify."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import uuid
import zipfile

REMOTE = 'https://github.com/jiwonpark7913/NL2EVENTLOG.git'
RELEASE_DIR = 'datasets/synthetic/commerceflow/r21_1'
RUNNER_PATH = RELEASE_DIR + '/execution/runner.py'
MODEL_ZIP = 'CommerceFlow_R21_1_Model_Inputs.zip'
EVALUATOR_ZIP = 'CommerceFlow_Benchmark_R21_1.zip'
QUESTIONS = 'CommerceFlow_R21_Queries_Only.csv'
ELIGIBLE = 'r21_eligible_request_db_conditions_EVALUATOR_ONLY.csv'
LEVELS = ('L05', 'L10', 'L15', 'L20')
CONDITION_COUNTS = {'L05': 16, 'L10': 36, 'L15': 60, 'L20': 120}
VERSION = 'commerceflow-r21.1-runner-v1'
QID = re.compile(r'CF[0-9]{3}-(EE|EI|IE)\Z')


class GuardError(RuntimeError):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code


def require(condition, code, detail):
    if not condition:
        raise GuardError(code, detail)


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def json_hash(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    return hashlib.sha256(raw).hexdigest()


def git_blob(path):
    path = Path(path)
    value = hashlib.sha1(f'blob {path.stat().st_size}\0'.encode())
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp-' + uuid.uuid4().hex)
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def error_record(error):
    return {'code': getattr(error, 'code', type(error).__name__), 'detail': str(error)}


def safe_relative(value):
    path = PurePosixPath(value)
    require(bool(value) and not path.is_absolute() and '..' not in path.parts
            and '\\' not in value and '\x00' not in value,
            'UNSAFE_PATH', f'Unsafe relative path: {value!r}')
    return path


def inventory(root):
    root = Path(root)
    result = {}
    for item in sorted(root.rglob('*')):
        require(not item.is_symlink(), 'SYMLINK', f'Symlinks are not admitted: {item}')
        if item.is_file():
            result[item.relative_to(root).as_posix()] = sha(item)
    return result


class GitSnapshot:
    """One explicit remote fetch, followed only by reads from the local object store."""

    def __init__(self, root):
        self.directory = Path(root) / 'repository.git'
        self.commit = None

    def command(self, *args):
        result = subprocess.run(['git', '--git-dir', str(self.directory), *args],
                                capture_output=True, timeout=180)
        require(result.returncode == 0, 'GIT_ERROR',
                f'Git {args[0]} failed: {result.stderr.decode(errors="replace")[:1500]}')
        return result.stdout

    def fetch(self):
        self.command('init', '--bare')
        try:
            self.command('fetch', '--no-tags', '--depth=1', REMOTE, 'refs/heads/main')
        except Exception as error:
            raise GuardError('REMOTE_FETCH_FAILED', 'Cannot verify current remote main; no local fallback.') from error
        self.commit = self.command('rev-parse', 'FETCH_HEAD^{commit}').decode().strip()
        require(re.fullmatch(r'[0-9a-f]{40}', self.commit), 'INVALID_COMMIT', 'Expected a full Git commit SHA.')
        return self.commit

    def tree(self, path):
        raw = self.command('ls-tree', '-r', '-z', self.commit, '--', path)
        files = {}
        for entry in raw.split(b'\0'):
            if not entry:
                continue
            header, name = entry.split(b'\t', 1)
            mode, kind, oid = header.decode().split()
            name = name.decode()
            safe_relative(name)
            require(kind == 'blob' and mode in {'100644', '100755'}, 'GIT_FILE_TYPE',
                    f'Unsupported Git file type: {name}')
            files[name] = oid
        return files

    def oid(self, path):
        return self.command('rev-parse', f'{self.commit}:{path}').decode().strip()

    def copy(self, path, destination):
        files = self.tree(path)
        require(files, 'MISSING_GIT_INPUT', f'Required input is absent from {self.commit}: {path}')
        result = {}
        for name, oid in files.items():
            target = Path(destination) / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('wb') as stream:
                command = subprocess.run(['git', '--git-dir', str(self.directory), 'cat-file', 'blob', oid],
                                         stdout=stream, stderr=subprocess.PIPE, timeout=180)
            require(command.returncode == 0 and git_blob(target) == oid, 'GIT_BLOB_MISMATCH', name)
            result[name] = {'commit': self.commit, 'git_blob': oid, 'sha256': sha(target)}
        return result


def extract_zip(archive, destination):
    """Strip exactly one archive root and reject traversal, duplicate files, and links."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(archive) as package:
        members = [entry for entry in package.infolist() if not entry.is_dir()]
        roots, seen = set(), set()
        for entry in members:
            path = safe_relative(entry.filename)
            require(len(path.parts) > 1, 'ZIP_LAYOUT', 'Expected one named root directory.')
            roots.add(path.parts[0])
            relative = PurePosixPath(*path.parts[1:])
            require(relative.as_posix() not in seen, 'ZIP_DUPLICATE', entry.filename)
            require(not stat.S_ISLNK(entry.external_attr >> 16), 'ZIP_SYMLINK', entry.filename)
            seen.add(relative.as_posix())
        require(len(roots) == 1, 'ZIP_LAYOUT', 'Expected exactly one archive root.')
        require(sum(entry.file_size for entry in members) < 4 * 1024**3, 'ZIP_SIZE', 'Archive exceeds the release size limit.')
        for entry in members:
            relative = PurePosixPath(*PurePosixPath(entry.filename).parts[1:])
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with package.open(entry) as source, target.open('wb') as output:
                shutil.copyfileobj(source, output)


def checksum_records(raw):
    expected = {}
    for line in raw.decode('utf-8-sig').splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r'([0-9a-f]{64}) [ *](.+)', line)
        require(match is not None, 'INVALID_CHECKSUMS', 'Malformed checksum record.')
        digest, relative = match.groups()
        safe_relative(relative)
        require(relative not in expected, 'INVALID_CHECKSUMS', 'Duplicate checksum record.')
        expected[relative] = digest
    return expected


def archive_inventory(archive):
    """Get authoritative member digests from the byte-pinned ZIP, never the editable run manifest."""
    with zipfile.ZipFile(archive) as package:
        matches = [name for name in package.namelist() if len(PurePosixPath(name).parts) == 2
                   and PurePosixPath(name).name == 'SHA256SUMS.txt']
        require(len(matches) == 1, 'INVALID_CHECKSUMS', 'Archive must have one root checksum file.')
        raw = package.read(matches[0])
    return checksum_records(raw) | {'SHA256SUMS.txt': hashlib.sha256(raw).hexdigest()}


def verify_checksums(root, *, extra_files=()):
    root = Path(root)
    sums = root / 'SHA256SUMS.txt'
    require(sums.is_file(), 'MISSING_CHECKSUMS', str(sums))
    expected = checksum_records(sums.read_bytes())
    actual = inventory(root)
    actual.pop('SHA256SUMS.txt', None)
    for name in extra_files:
        actual.pop(name, None)
    require(actual == expected, 'ARCHIVE_CONTENT_MISMATCH', f'Internal checksums or file inventory differ: {root}')


def csv_rows(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def quote(value):
    return '"' + value.replace('"', '""') + '"'


def schema_signature(connection):
    result = {}
    for (table,) in connection.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
        unique = []
        for _, name, is_unique, origin, partial in connection.execute(f'PRAGMA index_list({quote(table)})'):
            if is_unique:
                unique.append((origin, partial, tuple(row[2] for row in connection.execute(f'PRAGMA index_info({quote(name)})'))))
        result[table] = {
            'columns': list(connection.execute(f'PRAGMA table_info({quote(table)})')),
            'foreign_keys': sorted(connection.execute(f'PRAGMA foreign_key_list({quote(table)})')),
            'unique_keys': sorted(unique, key=repr),
        }
    return result


def validate_database(database, dictionary, schema, level):
    require(not Path(str(database) + '-wal').exists(), 'ACTIVE_WAL', str(database))
    with sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro', uri=True) as db:
        require(db.execute('PRAGMA integrity_check').fetchall() == [('ok',)], 'SQLITE_INTEGRITY', level)
        require(not db.execute('PRAGMA foreign_key_check').fetchall(), 'FOREIGN_KEY_VIOLATION', level)
        actual = schema_signature(db)
        dd = read_json(dictionary)
        require(set(dd) == set(actual), 'DD_SCHEMA_MISMATCH', f'{level}: dictionary table names differ.')
        for table, details in actual.items():
            require(set(dd[table].get('columns', {})) == {row[1] for row in details['columns']},
                    'DD_SCHEMA_MISMATCH', f'{level}.{table}: dictionary column names differ.')
        counts = {table: db.execute(f'SELECT count(*) FROM {quote(table)}').fetchone()[0] for table in actual}
    with sqlite3.connect(':memory:') as declared:
        denied = {sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA}
        declared.set_authorizer(lambda action, a, b, c, d: sqlite3.SQLITE_DENY
                                if action in denied or action == sqlite3.SQLITE_FUNCTION and b == 'load_extension'
                                else sqlite3.SQLITE_OK)
        declared.executescript(Path(schema).read_text(encoding='utf-8'))
        declared.set_authorizer(None)
        require(schema_signature(declared) == actual, 'SCHEMA_SQL_MISMATCH', level)
    require(len(actual) == int(level[1:]), 'TABLE_COUNT_MISMATCH', level)
    return {'tables': len(actual), 'columns': sum(len(value['columns']) for value in actual.values()),
            'rows': sum(counts.values()), 'rows_by_table': counts,
            'schema_sha256': sha(schema), 'database_sha256': sha(database), 'dictionary_sha256': sha(dictionary)}


def validate_contents(model, evaluator, public_questions, release):
    """Check the public/evaluator boundary and reference compatibility without inference."""
    model, evaluator = Path(model), Path(evaluator)
    expected_model = {'SHA256SUMS.txt'} | {
        f'databases/{level}/{name}' for level in LEVELS for name in ('database.sqlite', 'data_dictionary.json')}
    copied_questions = model / 'questions.csv'
    if copied_questions.exists():
        require(sha(copied_questions) == sha(public_questions), 'QUESTION_MISMATCH', 'Copied public questions differ.')
        expected_model.add('questions.csv')
    require(set(inventory(model)) == expected_model, 'MODEL_BOUNDARY', 'Unexpected model archive contents.')
    verify_checksums(model, extra_files=('questions.csv',))
    verify_checksums(evaluator)
    require(sha(public_questions) == sha(evaluator / QUESTIONS), 'QUESTION_MISMATCH', 'Public/evaluator question bytes differ.')
    questions = csv_rows(public_questions)
    require(len(questions) == 120 and len({row.get('variant_id') for row in questions}) == 120,
            'QUESTION_COHORT', 'Expected 120 distinct primary questions.')
    for row in questions:
        match = QID.fullmatch(row.get('variant_id', ''))
        require(set(row) == {'variant_id', 'query_type', 'query'} and match is not None
                and row['query_type'] == match.group(1) and bool(row['query'].strip())
                and re.search(r'[A-Za-z]', row['query']) is not None,
                'QUESTION_COHORT', 'Invalid public English question record.')
    require(Counter(row['query_type'] for row in questions) == {'EE': 70, 'EI': 25, 'IE': 25},
            'QUESTION_COHORT', 'Expected EE/EI/IE counts 70/25/25.')
    require(len({row['variant_id'].split('-')[0] for row in questions}) == 70,
            'QUESTION_COHORT', 'Expected 70 primary scenarios.')
    public = {row['variant_id']: row for row in questions}
    eligible = csv_rows(evaluator / ELIGIBLE)
    pairs = [(row['level'], row['variant_id']) for row in eligible]
    require(release.get('primary_request_level_conditions') == CONDITION_COUNTS
            and Counter(level for level, _ in pairs) == CONDITION_COUNTS and len(pairs) == 232,
            'ELIGIBILITY_MISMATCH', 'Expected the pinned primary request-level counts 16/36/60/120, totaling 232.')
    require(len(pairs) == len(set(pairs)) and {level for level, _ in pairs} == set(LEVELS),
            'ELIGIBILITY_MISMATCH', 'Duplicate conditions or unexpected levels.')
    for row in eligible:
        qid = row['variant_id']
        require(qid in public and row['query'] == public[qid]['query']
                and row['query_type'] == public[qid]['query_type'] and row['scenario_id'] == qid.split('-')[0],
                'ELIGIBILITY_MISMATCH', qid)
        folder = evaluator / 'draft_gold' / row['scenario_id'] / row['level']
        for filename, field in [('event_log.csv', 'event_log_sha256'), ('witness.csv', 'witness_csv_sha256')]:
            require(sha(folder / filename) == row[field], 'REFERENCE_MISMATCH', f'{row["level"]}/{qid}/{filename}')
    levels = {}
    for level in LEVELS:
        folder = f'databases/{level}'
        for filename, field in [('database.sqlite', 'db_sha256'), ('data_dictionary.json', 'dd_sha256')]:
            observed = sha(model / folder / filename)
            require(observed == sha(evaluator / folder / filename) == release['model_input_hashes'][level][field],
                    'INPUT_HASH_MISMATCH', f'{level}/{filename}')
        levels[level] = validate_database(model / folder / 'database.sqlite', model / folder / 'data_dictionary.json',
                                          evaluator / folder / 'schema.sql', level)
        reference = read_json(evaluator / 'evaluator' / 'manifests' / f'{level}.json')
        qids = [row['qid'] for row in reference['queries']]
        allowed = sorted(qid for current, qid in pairs if current == level)
        require(reference['database_sha256'] == levels[level]['database_sha256'] and reference['level'] == level
                and reference['dataset'] == 'CommerceFlow R21.1' and reference['timezone'] == 'UTC'
                and len(qids) == len(set(qids)) and sorted(qids) == allowed,
                'REFERENCE_MISMATCH', f'{level}: manifest and eligible QIDs differ.')
        for row in reference['queries']:
            scenario = row['qid'].split('-')[0]
            require(row['scenario_id'] == scenario, 'REFERENCE_MISMATCH', row['qid'])
            witness = (evaluator / 'draft_gold' / scenario / 'reference_witness.sql').read_text().strip().rstrip(';')
            expected = ('SELECT case_id, activity, timestamp, source_table, source_key AS source_record_id, '
                        'timestamp_unit AS source_timestamp_column, NULL AS occurrence_key FROM (\n' + witness + '\n)')
            require(row['sql'] == expected, 'REFERENCE_MISMATCH', f'{level}/{row["qid"]}: reference SQL differs.')
        levels[level]['eligible_qids'] = allowed
    require(len(levels['L20']['eligible_qids']) == 120, 'ELIGIBILITY_MISMATCH', 'L20 must cover all 120 primary questions.')
    require(all(levels['L20'][key] == release['L20'][key] for key in ('tables', 'columns', 'rows')),
            'RELEASE_COUNTS_MISMATCH', 'L20 counts differ from the release manifest.')
    return {'levels': levels, 'questions': 120, 'scenarios': 70, 'modes': {'EE': 70, 'EI': 25, 'IE': 25},
            'eligible_conditions': len(eligible), 'independent_human_signoff': 'not_assessed',
            'model_performance': 'not_run'}


def prepare(run_root, evaluator_bundle):
    root = Path(run_root).resolve()
    require(not root.exists(), 'OUTPUT_EXISTS', 'Prepare requires a new run directory.')
    root.mkdir(parents=True)
    manifest = {'runner': VERSION, 'runner_sha256': sha(__file__), 'status': 'PREPARING', 'started_at': now(),
                'remote': REMOTE, 'run_root': str(root), 'inference_started': False}
    path = root / 'input_manifest.json'
    write_json(path, manifest)
    try:
        git = GitSnapshot(root)
        manifest['commit'] = git.fetch()
        manifest['remote_fetch_time'] = now()
        source = root / 'source'
        release_path = f'{RELEASE_DIR}/release.json'
        records = git.copy(release_path, source)
        release = read_json(source / release_path)
        require(release.get('dataset') == 'CommerceFlow R21.1' and release.get('status') == 'frozen',
                'WRONG_RELEASE', 'Expected the frozen CommerceFlow R21.1 release.')
        evaluator_pin = release.get('evaluator_archive')
        require(isinstance(evaluator_pin, dict) and evaluator_pin.get('name') == EVALUATOR_ZIP
                and evaluator_pin.get('distribution') == 'external_user_supplied'
                and evaluator_pin.get('role') == 'evaluator_only' and evaluator_pin.get('model_input') is False,
                'EVALUATOR_PIN_MISSING', 'The pinned Git commit must register the exact externally supplied evaluator ZIP.')
        original_evaluator = Path(evaluator_bundle).resolve()
        require(original_evaluator.is_file(), 'EVALUATOR_BUNDLE_MISSING', 'Supply the registered evaluator ZIP explicitly; no search or download fallback exists.')
        require(original_evaluator.stat().st_size == evaluator_pin.get('bytes')
                and sha(original_evaluator) == evaluator_pin.get('sha256'),
                'EVALUATOR_BUNDLE_MISMATCH', 'Supplied evaluator ZIP differs from the same-commit release pin.')
        private_archive = root / 'evaluator_archive' / EVALUATOR_ZIP
        private_archive.parent.mkdir()
        shutil.copyfile(original_evaluator, private_archive)
        require(sha(private_archive) == evaluator_pin['sha256'], 'EVALUATOR_BUNDLE_MISMATCH', 'Evaluator ZIP changed while copying.')
        manifest['evaluator_archive'] = {'distribution': 'external_user_supplied', 'pin_commit': git.commit,
                                         'source_path': str(original_evaluator), 'snapshot_path': str(private_archive),
                                         'sha256': evaluator_pin['sha256'], 'bytes': evaluator_pin['bytes'],
                                         'role': 'evaluator_only', 'model_input': False}
        for name in (MODEL_ZIP, QUESTIONS):
            records.update(git.copy(f'{RELEASE_DIR}/{name}', source))
        records.update(git.copy(RUNNER_PATH, source))
        require(sha(source / RUNNER_PATH) == sha(__file__), 'STALE_RUNNER',
                'Use execution/runner.py from the same pinned release commit.')
        records.update(git.copy('AGENTS.md', source))
        records.update(git.copy('method/package', source))
        method_oid = git.oid('method/package')
        expected_oid = release.get('execution', {}).get('method_tree_oid')
        require(expected_oid is None or expected_oid == method_oid, 'METHOD_MISMATCH', 'Method tree differs from release execution pin.')
        require(read_json(source / 'method/package/freeze.json').get('version') == '1.2.0',
                'METHOD_MISMATCH', 'This launcher requires the preserved 1.2.0 package.')
        for name, pin in [(MODEL_ZIP, release['model_archive'])]:
            archive = source / RELEASE_DIR / name
            require(pin['name'] == name and archive.stat().st_size == pin['bytes'] and sha(archive) == pin['sha256'],
                    'ARCHIVE_HASH_MISMATCH', name)
        public_questions = source / RELEASE_DIR / QUESTIONS
        require(release['question_register']['name'] == QUESTIONS
                and sha(public_questions) == release['question_register']['sha256'], 'QUESTION_MISMATCH', QUESTIONS)
        extract_zip(source / RELEASE_DIR / MODEL_ZIP, root / 'model')
        extract_zip(private_archive, root / 'evaluator')
        validation = validate_contents(root / 'model', root / 'evaluator', public_questions, release)
        shutil.copyfile(public_questions, root / 'model' / 'questions.csv')
        manifest.update(status='READY', git_files=records, method_tree_oid=method_oid,
                        source_inventory=inventory(source), model_inventory=inventory(root / 'model'),
                        evaluator_inventory=inventory(root / 'evaluator'), evaluator_archive_inventory=inventory(root / 'evaluator_archive'), validation=validation,
                        method_identity=method_identity(source / 'method/package'),
                        runtime={'python': sys.version, 'executable': sys.executable, 'sqlite': sqlite3.sqlite_version})
        for directory in (source, root / 'model', root / 'evaluator', root / 'evaluator_archive'):
            for file in directory.rglob('*'):
                if file.is_file():
                    file.chmod(0o444)
        manifest['finished_at'] = now()
        write_json(path, manifest)
        return manifest
    except BaseException as error:
        manifest.update(status='BLOCKED', finished_at=now(), error=error_record(error))
        write_json(path, manifest)
        raise


def method_identity(package):
    files = inventory(package)
    return {'package_sha256': json_hash(files),
            'source_sha256': json_hash({path: value for path, value in files.items() if path.endswith('.py')}),
            'prompt_sha256': json_hash({path: value for path, value in files.items() if '/prompts/' in path}),
            'dependencies_sha256': json_hash({path: value for path, value in files.items()
                                             if path.endswith(('.lock', '.toml'))}),
            'configuration_sha256': json_hash({path: value for path, value in files.items()
                                              if '/configs/' in path or path.endswith('eeg_configuration.py')})}


def verify(run_root):
    root = Path(run_root).resolve()
    manifest = read_json(root / 'input_manifest.json')
    require(manifest.get('status') == 'READY', 'SNAPSHOT_NOT_READY', 'Input preparation has not passed.')
    require(manifest.get('remote') == REMOTE and manifest.get('run_root') == str(root)
            and manifest.get('runner') == VERSION and manifest.get('runner_sha256') == sha(__file__),
            'SNAPSHOT_IDENTITY', 'Remote, location, or launcher identity differs from the pinned preparation.')
    git = GitSnapshot(root)
    git.commit = manifest['commit']
    require(re.fullmatch(r'[0-9a-f]{40}', git.commit) is not None, 'INVALID_COMMIT', 'Invalid snapshot commit.')
    require(git.oid('method/package') == manifest['method_tree_oid'], 'MIXED_COMMIT', 'Method commit binding differs.')
    for name in ('source', 'model', 'evaluator', 'evaluator_archive'):
        require(inventory(root / name) == manifest[name + '_inventory'], 'STALE_INPUT', f'Pinned {name} contents changed.')
    required_paths = [f'{RELEASE_DIR}/{name}' for name in ('release.json', MODEL_ZIP, QUESTIONS)]
    required_paths += [RUNNER_PATH, 'method/package', 'AGENTS.md']
    pinned = {}
    for required in required_paths:
        entries = git.tree(required)
        require(entries, 'MISSING_GIT_INPUT', required)
        pinned.update(entries)
    require(set(manifest['git_files']) == set(pinned) == set(inventory(root / 'source')),
            'MIXED_COMMIT', 'Source inventory does not equal the required pinned Git trees.')
    for relative, record in manifest['git_files'].items():
        require(record['commit'] == git.commit and record['git_blob'] == pinned.get(relative),
                'MIXED_COMMIT', f'Git commit/blob differs: {relative}')
        file = root / 'source' / safe_relative(relative)
        require(git_blob(file) == record['git_blob'] and sha(file) == record['sha256'],
                'GIT_BLOB_MISMATCH', relative)
    require(sha(root / 'source' / RUNNER_PATH) == sha(__file__), 'STALE_RUNNER', 'Launcher differs from its pinned Git blob.')
    release = read_json(root / 'source' / RELEASE_DIR / 'release.json')
    release_pin = release['evaluator_archive']
    private = manifest['evaluator_archive']
    require(private['pin_commit'] == git.commit and private['sha256'] == release_pin['sha256']
            and private['bytes'] == release_pin['bytes'] and private['model_input'] is False
            and private['distribution'] == release_pin['distribution'] == 'external_user_supplied'
            and private['role'] == release_pin['role'] == 'evaluator_only'
            and sha(root / 'evaluator_archive' / EVALUATOR_ZIP) == release_pin['sha256'],
            'MIXED_COMMIT', 'Private evaluator archive no longer matches the Git release pin.')
    model_archive = root / 'source' / RELEASE_DIR / MODEL_ZIP
    require(sha(model_archive) == release['model_archive']['sha256'], 'ARCHIVE_HASH_MISMATCH', MODEL_ZIP)
    expected_model = archive_inventory(model_archive) | {
        'questions.csv': sha(root / 'source' / RELEASE_DIR / QUESTIONS)}
    require(inventory(root / 'model') == expected_model, 'INPUT_HASH_MISMATCH', 'Model inputs differ from the pinned Git archive.')
    require(inventory(root / 'evaluator') == archive_inventory(root / 'evaluator_archive' / EVALUATOR_ZIP),
            'INPUT_HASH_MISMATCH', 'Evaluator inputs differ from the externally supplied byte-pinned archive.')
    actual_validation = validate_contents(root / 'model', root / 'evaluator',
                                          root / 'source' / RELEASE_DIR / QUESTIONS, release)
    require(actual_validation == manifest['validation'], 'VALIDATION_MISMATCH', 'Saved validation metadata is stale or edited.')
    require(method_identity(root / 'source/method/package') == manifest['method_identity'],
            'METHOD_MISMATCH', 'Frozen package identity changed.')
    return manifest


def verify_eeg(directory, manifest, level):
    directory = Path(directory).resolve()
    receipt_path = directory / 'builder_provenance.json'
    require(receipt_path.is_file(), 'EEG_PROVENANCE_MISSING', 'Rebuild the EEG through this launcher; no verified builder receipt exists.')
    receipt = read_json(receipt_path)
    builder_commit = receipt.get('built_from_commit', '')
    identity_fields = ('source_sha256', 'prompt_sha256', 'configuration_sha256', 'dependencies_sha256')
    require(receipt.get('status') == 'BUILT' and re.fullmatch(r'[0-9a-f]{40}', builder_commit) is not None
            and receipt.get('level') == level
            and all(receipt.get('method_identity', {}).get(key) == manifest['method_identity'][key] for key in identity_fields)
            and receipt.get('provider') in {'anthropic', 'openai', 'local'} and bool(receipt.get('model')),
                'STALE_EEG', 'EEG builder provenance, level, provider, or builder code identity differs.')
    for name in ('eeg.json', 'index.sqlite', 'snapshot.json'):
        require((directory / name).is_file() and not (directory / name).is_symlink()
                and receipt.get('artifact_sha256', {}).get(name) == sha(directory / name), 'STALE_EEG', name)
    graph, snapshot = read_json(directory / 'eeg.json'), read_json(directory / 'snapshot.json')
    inputs = manifest['validation']['levels'][level]
    config = graph.get('build_configuration')
    require(snapshot.get('database_sha256') == inputs['database_sha256']
            and snapshot.get('dictionary_sha256') == inputs['dictionary_sha256'], 'STALE_EEG', 'EEG DB/DD differs.')
    require(snapshot.get('eeg_sha256') == json_hash(graph)
            and snapshot.get('index_sha256') == sha(directory / 'index.sqlite'), 'STALE_EEG', 'EEG/index snapshot differs.')
    require(isinstance(config, dict) and config.get('model') == receipt['model']
            and snapshot.get('construction_configuration') == config
            and snapshot.get('construction_configuration_sha256') == json_hash(config)
            and receipt.get('construction_configuration_sha256') == json_hash(config),
            'STALE_EEG', 'Builder configuration is not provably identical.')
    return receipt


def invoke(run_root, command, level, provider, model, output, *, qid=None, eeg=None):
    root = Path(run_root).resolve()
    require((root / 'input_manifest.json').is_file(), 'MISSING_MANIFEST', 'Run prepare first.')
    identifier = uuid.uuid4().hex
    record_path = root / 'actions' / (identifier + '.json')
    record = {'runner': VERSION, 'command': command, 'started_at': now(), 'status': 'PREFLIGHT',
              'level': level, 'provider': provider, 'model': model, 'qid': qid, 'inference_started': False}
    write_json(record_path, record)
    try:
        manifest = verify(root)
        record['commit'] = manifest['commit']
        require(command in {'build', 'extract'} and level in LEVELS and provider in {'anthropic', 'openai', 'local'}
                and isinstance(model, str) and model.strip() and not model.startswith('-'),
                'EXPLICIT_MODEL_REQUIRED', 'Specify a supported provider and exact model identifier.')
        output = Path(output).resolve()
        require(output.is_relative_to(root / 'outputs') and output != root / 'outputs' and not output.exists(),
                'OUTPUT_EXISTS_OR_UNSAFE', 'Choose a new directory below this snapshot\'s outputs/.')
        package = root / 'source/method/package'
        database = root / 'model/databases' / level / 'database.sqlite'
        dictionary = root / 'model/databases' / level / 'data_dictionary.json'
        argv = [sys.executable, '-m', 'nl2eventlog', command, '--database', str(database),
                '--dictionary', str(dictionary), '--provider', provider, '--model', model, '--output', str(output)]
        if command == 'extract':
            require(isinstance(qid, str) and QID.fullmatch(qid) is not None
                    and qid in manifest['validation']['levels'][level]['eligible_qids'], 'INELIGIBLE_QID', str(qid))
            require(eeg is not None, 'EEG_PROVENANCE_MISSING', 'Provide a verified EEG directory.')
            builder = verify_eeg(eeg, manifest, level)
            records = {row['variant_id']: row for row in csv_rows(root / 'model/questions.csv')}
            question = records[qid]['query']
            argv += ['--eeg', str(Path(eeg).resolve()), '--question', question]
            record.update(question_sha256=hashlib.sha256(question.encode()).hexdigest(),
                          builder_provenance_sha256=sha(Path(eeg) / 'builder_provenance.json'),
                          builder_model=builder['model'], builder_commit=builder['built_from_commit'])
        else:
            # A fresh private cache avoids accidentally resuming an unrelated construction.
            argv += ['--cache', str(root / 'cache' / identifier)]
        environment = os.environ.copy()
        environment.update(PYTHONPATH=str(package), PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1')
        output.parent.mkdir(parents=True, exist_ok=True)
        stdout = root / 'actions' / (identifier + '.stdout.log')
        stderr = root / 'actions' / (identifier + '.stderr.log')
        record.update(status='RUNNING', output=str(output), stdout=str(stdout), stderr=str(stderr),
                      input_manifest_sha256=sha(root / 'input_manifest.json'), inference_started=True)
        write_json(record_path, record)
        with stdout.open('w') as out, stderr.open('w') as err:
            result = subprocess.run(argv, cwd=package, env=environment, stdout=out, stderr=err)
        record['returncode'] = result.returncode
        require(result.returncode in ({0} if command == 'build' else {0, 2}), 'METHOD_FAILED',
                f'CLI failed with exit {result.returncode}; inspect the saved logs before resuming.')
        # Recheck the immutable inputs after the subprocess, before accepting its artifacts.
        verify(root)
        if command == 'build':
            graph = read_json(output / 'eeg.json')
            receipt = {'status': 'BUILT', 'built_from_commit': manifest['commit'], 'level': level, 'provider': provider,
                       'model': model, 'method_identity': manifest['method_identity'],
                       'construction_configuration_sha256': json_hash(graph.get('build_configuration')),
                       'artifact_sha256': {name: sha(output / name) for name in ('eeg.json', 'index.sqlite', 'snapshot.json')},
                       'action_id': identifier, 'completed_at': now()}
            write_json(output / 'builder_provenance.json', receipt)
            verify_eeg(output, manifest, level)
        else:
            require((output / 'receipt.json').is_file(), 'MISSING_RESULT', 'No saved extraction receipt.')
            result_receipt = read_json(output / 'receipt.json')
            require(result_receipt.get('release', {}).get('database_sha256') == sha(database),
                    'RESULT_INPUT_MISMATCH', 'Extraction receipt does not bind this database.')
            record['terminal_status'] = result_receipt.get('outcome', {}).get('status')
        record.update(status='COMPLETED', finished_at=now())
        write_json(record_path, record)
        return record
    except BaseException as error:
        record.update(status='FAILED' if record['inference_started'] else 'BLOCKED', finished_at=now(), error=error_record(error))
        write_json(record_path, record)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('prepare', 'verify', 'build', 'extract'):
        child = sub.add_parser(command)
        child.add_argument('--run-root', type=Path, required=True)
        if command == 'prepare':
            child.add_argument('--evaluator-bundle', type=Path, required=True)
        if command in {'build', 'extract'}:
            child.add_argument('--level', choices=LEVELS, required=True)
            child.add_argument('--provider', choices=('anthropic', 'openai', 'local'), required=True)
            child.add_argument('--model', required=True)
            child.add_argument('--output', type=Path, required=True)
        if command == 'extract':
            child.add_argument('--qid', required=True)
            child.add_argument('--eeg', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'prepare':
            result = prepare(args.run_root, args.evaluator_bundle)
        elif args.command == 'verify':
            receipt = {'command': 'verify', 'started_at': now(), 'inference_started': False}
            try:
                result = verify(args.run_root)
                receipt.update(status='PASS', commit=result['commit'])
            except BaseException as error:
                receipt.update(status='BLOCKED', error=error_record(error))
                raise
            finally:
                if args.run_root.is_dir():
                    receipt['finished_at'] = now()
                    write_json(args.run_root / 'actions' / ('verify-' + uuid.uuid4().hex + '.json'), receipt)
        else:
            result = invoke(args.run_root, args.command, args.level, args.provider, args.model, args.output,
                            qid=getattr(args, 'qid', None), eeg=getattr(args, 'eeg', None))
        print(json.dumps({'status': result['status'], 'commit': result['commit'], 'run_root': str(args.run_root.resolve())}))
        return 0
    except Exception as error:
        print(json.dumps({'status': 'BLOCKED', 'error': error_record(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
