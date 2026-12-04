"""Offline integration tests using a temporary Git repository, never a model or credentials."""

import csv
import io
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

import runner


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        out = csv.DictWriter(stream, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def archive(source, output, prefix):
    sums = '\n'.join(f'{value}  {name}' for name, value in runner.inventory(source).items()) + '\n'
    (source / 'SHA256SUMS.txt').write_text(sums)
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as packed:
        for path in sorted(source.rglob('*')):
            if path.is_file():
                packed.write(path, prefix + '/' + path.relative_to(source).as_posix())


def make_fixture(parent):
    """Real ZIP/SQLite/Git fixtures with the frozen 120-question shape; no inference code."""
    repo, model, full = parent / 'remote', parent / 'model', parent / 'full'
    release_dir = repo / runner.RELEASE_DIR
    release_dir.mkdir(parents=True)
    inputs, counts = {}, {}
    for level in runner.LEVELS:
        folder = model / 'databases' / level
        folder.mkdir(parents=True)
        statements, dd = [], {}
        with sqlite3.connect(folder / 'database.sqlite') as db:
            for number in range(1, int(level[1:]) + 1):
                table = f't{number:02d}'
                sql = f'CREATE TABLE {table} (id INTEGER PRIMARY KEY, event_time TEXT NOT NULL);'
                statements.append(sql)
                db.execute(sql)
                db.execute(f'INSERT INTO {table} VALUES (1, ?)', ('2026-01-01 00:00:00',))
                dd[table] = {'columns': {'id': {'description': 'Key'}, 'event_time': {'description': 'Occurrence time'}}}
        runner.write_json(folder / 'data_dictionary.json', dd)
        destination = full / 'databases' / level
        shutil.copytree(folder, destination)
        (destination / 'schema.sql').write_text('\n'.join(statements))
        inputs[level] = {'db_sha256': runner.sha(folder / 'database.sqlite'), 'dd_sha256': runner.sha(folder / 'data_dictionary.json')}
        counts[level] = {'tables': int(level[1:]), 'columns': int(level[1:]) * 2, 'rows': int(level[1:])}
    questions = [{'variant_id': f'CF{number:03d}-{mode}', 'query_type': mode,
                  'query': f'Show recorded events for each object in scenario {number}.'}
                 for mode, numbers in [('EE', range(1, 71)), ('EI', range(1, 26)), ('IE', range(26, 51))]
                 for number in numbers]
    write_csv(release_dir / runner.QUESTIONS, questions)
    shutil.copyfile(release_dir / runner.QUESTIONS, full / runner.QUESTIONS)
    witness = ("SELECT id AS case_id, 'Recorded' AS activity, event_time AS timestamp, "
               "'t01' AS source_table, id AS source_key, 'event_time' AS timestamp_unit FROM t01")
    wrapped = ('SELECT case_id, activity, timestamp, source_table, source_key AS source_record_id, '
               'timestamp_unit AS source_timestamp_column, NULL AS occurrence_key FROM (\n' + witness + '\n)')
    eligible = []
    for level in runner.LEVELS:
        refs = []
        for question in questions[:runner.CONDITION_COUNTS[level]]:
            qid = question['variant_id']
            sid = qid.split('-')[0]
            folder = full / 'draft_gold' / sid
            folder.mkdir(parents=True, exist_ok=True)
            (folder / 'reference_witness.sql').write_text(witness + ';\n')
            for name in ('event_log.csv', 'witness.csv'):
                path = folder / level / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('case_id,activity,timestamp\n1,Recorded,2026-01-01 00:00:00\n')
            eligible.append({**question, 'scenario_id': sid, 'level': level,
                             'event_log_sha256': runner.sha(folder / level / 'event_log.csv'),
                             'witness_csv_sha256': runner.sha(folder / level / 'witness.csv')})
            refs.append({'qid': qid, 'scenario_id': sid, 'case_table': 't01', 'answerable': True, 'sql': wrapped})
        runner.write_json(full / 'evaluator/manifests' / f'{level}.json',
                          {'dataset': 'CommerceFlow R21.1', 'level': level, 'timezone': 'UTC',
                           'database_sha256': inputs[level]['db_sha256'], 'queries': refs})
    write_csv(full / runner.ELIGIBLE, eligible)
    archive(model, release_dir / runner.MODEL_ZIP, 'CommerceFlow_R21_1_Model_Inputs')
    archive(full, parent / runner.EVALUATOR_ZIP, 'CommerceFlow_Benchmark_R21_1')
    release = {'dataset': 'CommerceFlow R21.1', 'status': 'frozen', 'L20': counts['L20'], 'model_input_hashes': inputs,
               'primary_request_level_conditions': dict(runner.CONDITION_COUNTS),
               'question_register': {'name': runner.QUESTIONS, 'sha256': runner.sha(release_dir / runner.QUESTIONS)}}
    for name, key in [(runner.MODEL_ZIP, 'model_archive'), (runner.EVALUATOR_ZIP, 'evaluator_archive')]:
        path = (parent if key == 'evaluator_archive' else release_dir) / name
        release[key] = {'name': name, 'bytes': path.stat().st_size, 'sha256': runner.sha(path)}
    release['evaluator_archive'].update(distribution='external_user_supplied', role='evaluator_only', model_input=False)
    runner.write_json(release_dir / 'release.json', release)
    (release_dir / 'execution').mkdir()
    shutil.copyfile(Path(runner.__file__), release_dir / 'execution/runner.py')
    package = repo / 'method/package'
    runner.write_json(package / 'freeze.json', {'version': '1.2.0'})
    (package / 'nl2eventlog/prompts').mkdir(parents=True)
    (package / 'nl2eventlog/__init__.py').write_text('')
    (package / 'nl2eventlog/__main__.py').write_text("raise RuntimeError('Fixture must never perform inference')\n")
    (package / 'nl2eventlog/prompts/build.md').write_text('Fixture prompt.')
    (repo / 'AGENTS.md').write_text('Fixture input provenance contract.\n')
    subprocess.run(['git', 'init', '--initial-branch=main', str(repo)], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Test Fixture', '-c', 'user.email=fixture@example.invalid',
                    'commit', '-m', 'Offline fixture'], check=True, capture_output=True)
    return repo


class RunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace = tempfile.TemporaryDirectory(prefix='commerceflow-runner-tests-')
        cls.root = Path(cls.workspace.name)
        cls.remote = make_fixture(cls.root / 'fixture')
        cls.bundle = cls.root / 'fixture' / runner.EVALUATOR_ZIP

    @classmethod
    def tearDownClass(cls):
        cls.workspace.cleanup()

    def setUp(self):
        self.case = tempfile.TemporaryDirectory(dir=self.root)
        self.run = Path(self.case.name) / 'snapshot'
        original = runner.GitSnapshot.command

        def fixture_transport(snapshot, *args):
            # Only this test-only monkeypatch replaces the production remote.
            if args[0] == 'fetch':
                self.assertEqual(args[3], runner.REMOTE)
                args = (*args[:3], str(self.remote), *args[4:])
            return original(snapshot, *args)

        self.transport = mock.patch.object(runner.GitSnapshot, 'command', fixture_transport)
        self.transport.start()

    def tearDown(self):
        self.transport.stop()
        self.case.cleanup()

    def assert_blocked_before_inference(self, expected, **kwargs):
        live_run = runner.subprocess.run
        calls = []

        def no_model_call(argv, **options):
            if argv[0] == sys.executable:
                calls.append(argv)
                raise AssertionError('Inference must not be invoked')
            return live_run(argv, **options)

        with mock.patch.object(runner.subprocess, 'run', side_effect=no_model_call):
            with self.assertRaises(runner.GuardError) as raised:
                runner.invoke(self.run, kwargs.pop('command', 'build'), 'L20', 'local', 'fixture-model',
                              self.run / 'outputs/result', **kwargs)
        self.assertEqual(raised.exception.code, expected)
        self.assertEqual(calls, [])
        receipt = runner.read_json(next((self.run / 'actions').glob('*.json')))
        self.assertFalse(receipt['inference_started'])
        self.assertEqual(receipt['status'], 'BLOCKED')

    def test_valid_prepare_and_resume_without_remote_fetch(self):
        result = runner.prepare(self.run, self.bundle)
        self.assertEqual(result['status'], 'READY')
        self.assertEqual(result['validation']['questions'], 120)
        self.assertEqual(result['validation']['modes'], {'EE': 70, 'EI': 25, 'IE': 25})
        with mock.patch.object(runner.GitSnapshot, 'fetch', side_effect=AssertionError('Resume must not fetch')):
            self.assertEqual(runner.verify(self.run)['commit'], result['commit'])

    def test_stale_database_is_blocked_before_inference(self):
        runner.prepare(self.run, self.bundle)
        database = self.run / 'model/databases/L20/database.sqlite'
        database.chmod(0o644)
        with database.open('ab') as stream:
            stream.write(b'stale')
        self.assert_blocked_before_inference('STALE_INPUT')

    def test_wrong_dictionary_is_blocked_before_inference(self):
        runner.prepare(self.run, self.bundle)
        dictionary = self.run / 'model/databases/L20/data_dictionary.json'
        dictionary.chmod(0o644)
        shutil.copyfile(self.run / 'model/databases/L15/data_dictionary.json', dictionary)
        self.assert_blocked_before_inference('STALE_INPUT')

    def test_rehashed_local_inventory_cannot_admit_wrong_dictionary(self):
        runner.prepare(self.run, self.bundle)
        dictionary = self.run / 'model/databases/L20/data_dictionary.json'
        dictionary.chmod(0o644)
        shutil.copyfile(self.run / 'model/databases/L15/data_dictionary.json', dictionary)
        path = self.run / 'input_manifest.json'
        manifest = runner.read_json(path)
        manifest['model_inventory'] = runner.inventory(self.run / 'model')
        runner.write_json(path, manifest)
        self.assert_blocked_before_inference('INPUT_HASH_MISMATCH')

    def test_edited_validation_metadata_is_blocked(self):
        runner.prepare(self.run, self.bundle)
        path = self.run / 'input_manifest.json'
        manifest = runner.read_json(path)
        manifest['validation']['levels']['L20']['eligible_qids'].append('CF999-EE')
        runner.write_json(path, manifest)
        self.assert_blocked_before_inference('VALIDATION_MISMATCH')

    def test_old_launcher_is_rejected(self):
        original = runner.sha

        def old_launcher(path):
            return '0' * 64 if Path(path).resolve() == Path(runner.__file__).resolve() else original(path)

        with mock.patch.object(runner, 'sha', side_effect=old_launcher):
            with self.assertRaises(runner.GuardError) as raised:
                runner.prepare(self.run, self.bundle)
        self.assertEqual(raised.exception.code, 'STALE_RUNNER')

    def test_mixed_commit_is_blocked_before_inference(self):
        runner.prepare(self.run, self.bundle)
        path = self.run / 'input_manifest.json'
        value = runner.read_json(path)
        next(iter(value['git_files'].values()))['commit'] = '0' * 40
        runner.write_json(path, value)
        self.assert_blocked_before_inference('MIXED_COMMIT')

    def test_remote_fetch_failure_has_blocked_manifest(self):
        original = runner.GitSnapshot.command

        def unavailable(snapshot, *args):
            if args[0] == 'fetch':
                raise OSError('Simulated remote outage')
            return original(snapshot, *args)

        with mock.patch.object(runner.GitSnapshot, 'command', unavailable):
            with self.assertRaises(runner.GuardError) as raised:
                runner.prepare(self.run, self.bundle)
        self.assertEqual(raised.exception.code, 'REMOTE_FETCH_FAILED')
        value = runner.read_json(self.run / 'input_manifest.json')
        self.assertEqual(value['status'], 'BLOCKED')
        self.assertFalse(value['inference_started'])

    def test_external_evaluator_requires_same_commit_pin(self):
        original = runner.read_json

        def missing(path):
            result = original(path)
            if Path(path).name == 'release.json':
                result.pop('evaluator_archive', None)
            return result

        with mock.patch.object(runner, 'read_json', missing):
            with self.assertRaises(runner.GuardError) as raised:
                runner.prepare(self.run, self.bundle)
        self.assertEqual(raised.exception.code, 'EVALUATOR_PIN_MISSING')
        self.assertFalse((self.run / 'model').exists())
        self.assertFalse(runner.read_json(self.run / 'input_manifest.json')['inference_started'])

    def test_missing_external_evaluator_is_blocked(self):
        with self.assertRaises(runner.GuardError) as raised:
            runner.prepare(self.run, self.run.parent / 'absent.zip')
        self.assertEqual(raised.exception.code, 'EVALUATOR_BUNDLE_MISSING')
        self.assertFalse(runner.read_json(self.run / 'input_manifest.json')['inference_started'])

    def test_wrong_external_evaluator_is_blocked(self):
        bad = self.run.parent / 'wrong.zip'
        bad.write_bytes(b'Wrong version')
        with self.assertRaises(runner.GuardError) as raised:
            runner.prepare(self.run, bad)
        self.assertEqual(raised.exception.code, 'EVALUATOR_BUNDLE_MISMATCH')
        self.assertFalse(runner.read_json(self.run / 'input_manifest.json')['inference_started'])

    def eeg_fixture(self, manifest):
        directory = self.run / 'outputs/eeg'
        directory.mkdir(parents=True)
        config = {'model': 'fixture-builder'}
        graph = {'build_configuration': config}
        runner.write_json(directory / 'eeg.json', graph)
        (directory / 'index.sqlite').write_bytes(b'fixture-index-only')
        level = manifest['validation']['levels']['L20']
        snapshot = {'database_sha256': level['database_sha256'], 'dictionary_sha256': level['dictionary_sha256'],
                    'eeg_sha256': runner.json_hash(graph), 'index_sha256': runner.sha(directory / 'index.sqlite'),
                    'construction_configuration': config, 'construction_configuration_sha256': runner.json_hash(config)}
        runner.write_json(directory / 'snapshot.json', snapshot)
        provenance = {'status': 'BUILT', 'built_from_commit': manifest['commit'], 'level': 'L20', 'provider': 'local',
                      'model': 'fixture-builder', 'method_identity': manifest['method_identity'],
                      'construction_configuration_sha256': runner.json_hash(config),
                      'artifact_sha256': {name: runner.sha(directory / name) for name in ('eeg.json', 'index.sqlite', 'snapshot.json')}}
        runner.write_json(directory / 'builder_provenance.json', provenance)
        return directory

    def test_eeg_reuse_after_metadata_only_commit(self):
        original_manifest = runner.prepare(self.run, self.bundle)
        eeg = self.eeg_fixture(original_manifest)
        newer = self.run.parent / 'metadata-remote'
        subprocess.run(['git', 'clone', '--local', str(self.remote), str(newer)], check=True, capture_output=True)
        (newer / 'README.md').write_text('A documentation-only update.\n')
        subprocess.run(['git', '-C', str(newer), 'add', 'README.md'], check=True, capture_output=True)
        subprocess.run(['git', '-C', str(newer), '-c', 'user.name=Test Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-m', 'Documentation only'], check=True, capture_output=True)
        self.remote = newer
        current = runner.prepare(self.run.parent / 'new-snapshot', self.bundle)
        self.assertNotEqual(original_manifest['commit'], current['commit'])
        checked = runner.verify_eeg(eeg, current, 'L20')
        self.assertEqual(checked['built_from_commit'], original_manifest['commit'])

    def test_stale_eeg_is_blocked_before_inference(self):
        manifest = runner.prepare(self.run, self.bundle)
        directory = self.eeg_fixture(manifest)
        runner.verify_eeg(directory, manifest, 'L20')
        (directory / 'eeg.json').write_text('{}')
        self.assert_blocked_before_inference('STALE_EEG', command='extract', qid='CF001-EE', eeg=directory)

    def test_missing_builder_provenance_is_blocked(self):
        runner.prepare(self.run, self.bundle)
        directory = self.run / 'outputs/unproven'
        directory.mkdir(parents=True)
        self.assert_blocked_before_inference('EEG_PROVENANCE_MISSING', command='extract', qid='CF001-EE', eeg=directory)

    def test_question_id_is_registered_and_can_contain_hyphen(self):
        manifest = runner.prepare(self.run, self.bundle)
        self.assertIsNotNone(runner.QID.fullmatch('CF001-EE'))
        self.assertIn('CF001-EE', manifest['validation']['levels']['L20']['eligible_qids'])
        self.assert_blocked_before_inference('INELIGIBLE_QID', command='extract', qid='CF999-EE', eeg=self.run / 'absent')


if __name__ == '__main__':
    unittest.main()
