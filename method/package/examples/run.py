"""Build a logistics EEG and reuse it for two offline example requests."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

from nl2eventlog.common.artifacts import digest, write
from nl2eventlog.runtime import HAIKU, prepare_eeg, run, save_eeg, save_release
from nl2eventlog.step1_understand.eeg_configuration import DbuConfig
from nl2eventlog.step2_retrieve_and_interpret.serialize_role_payloads import restore_payload

FIXTURE = Path(__file__).resolve().parent
EXPLICIT = 'List actual dispatches and receipts for each depot, assigned to sender and receiver respectively.'
IMPLICIT = 'Show the actual handoffs from dispatch through receipt so we can examine depot operations.'


class ExampleEncoder:
    """Supply fixture vectors to exercise ranking with no model download."""

    def encode(self, texts):
        """PURPOSE: Replay fixed relevance vectors. INPUT: Public request and ED text. OUTPUT: Two-dimensional vectors."""
        return [[1.0, 0.0] if 'dispatch' in text.lower() or 'receiv' in text.lower() else [0.0, 1.0]
                for text in texts]


class ExampleClient:
    """Return deterministic structured replies on the fictional depot fixture."""

    def __init__(self):
        """PURPOSE: Initialize scripted structured inference. INPUT: None. OUTPUT: SDK-shaped adapter."""
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))
        self.roles = []
        self.calls = []

    def create(self, **kwargs):
        """PURPOSE: Replay the fixture's semantic choices using runtime request handles.
        INPUT: Actual prompt/schema with public data. OUTPUT: In-memory SDK-style completion.
        """
        self.calls.append(kwargs)
        role = kwargs['response_format']['json_schema']['name']
        self.roles.append(role)
        body = kwargs['messages'][-1]['content']
        payload = json.loads(body.split('\n', 1)[1].rsplit('\n', 1)[0] if body.startswith('<runtime_data>') else body)
        if '$pool' in payload:
            payload = restore_payload(payload)
        if role == 'entity_identification_review':
            reply = {'descriptions': []}
        elif role == 'entity_classification_review':
            reply = {'pair_decisions': []}
        elif role == 'entity_type_naming_review':
            reply = {'names': [], 'representation_names': []}
        elif role == 'column_activity_semantics':
            fixture_clocks = {
                'C:depots.commissioned_at': 'Depot commissioned',
                'C:transfers.dispatched_at': 'Dispatched',
                'C:transfers.received_at': 'Received',
            }
            source = next((item for item in payload['evidence'] if item['id'] in fixture_clocks
                           and item['id'] == f"C:{payload['table']}.{payload['timestamp_unit']['columns'][0]}"), None)
            reply = (dict(status='supported', activity_name=fixture_clocks[source['id']], occurrence='supported',
                          time_role='business_occurrence', reason='The source defines the moment of the action.',
                          citations=[{'evidence_id': source['id'], 'quote': source['text']}]) if source else
                     dict(status='unresolved', activity_name=None, occurrence='unresolved', time_role='unknown',
                          reason='Outside this fixture’s annotated clock scope.', citations=[]))
        elif role == 'entity_event_review':
            definitions = payload['definitions']
            reply = dict(reviewed=[d['id'] for d in definitions], duplicates=[],
                         paths=[dict(id=p['id'], status='uncertain', role='unspecified', reason='', evidence=[])
                                for d in definitions for p in d['paths']])
        elif role == 'minimal_intent':
            reply = {'objective': 'Examine depot handoffs', 'case_intent': 'Logistics Depot',
                     'activity_intent': 'Actual transfer dispatch and receipt', 'activity_mode': 'explicit'}
        elif role == 'case_choice':
            cards = [card for card in payload['cases'] if 'depot' in card['name'].lower()]
            reply = {'choice': cards[0]['choices'][0]['choice']}
        elif role == 'event_choices':
            roles = {'dispatched_at': 'sender', 'received_at': 'receiver'}
            reply = {'choices': [option['choice'] for event in payload['events'] for option in event['choices']
                                 if any(option['role'] == wanted and column in event['clock']['columns']
                                        for column, wanted in roles.items())]}
        else:
            raise AssertionError('Unexpected fixture role ' + role)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps(reply), refusal=None), finish_reason='stop')],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15))


def make_database(path):
    """PURPOSE: Create the example SQLite snapshot. INPUT: New target path. OUTPUT: Populated SQLite file."""
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript((FIXTURE/'source.sql').read_text())


def make_gold(database):
    """PURPOSE: Author the example reference by independent source projection.
    INPUT: Synthetic depot database. OUTPUT: Evaluator-only manifest with occurrence witnesses and reviewed labels.
    """
    with closing(sqlite3.connect(database)) as connection:
        connection.row_factory = sqlite3.Row
        rows = [dict(row) for row in connection.execute("""
            SELECT sender_id AS case_id, 'Transfer dispatched' AS activity, dispatched_at AS timestamp,
                'transfers' AS source_table, id AS source_record_id, 'dispatched_at' AS source_timestamp_column
            FROM transfers
            UNION ALL
            SELECT receiver_id, 'Transfer received', received_at, 'transfers', id, 'received_at' FROM transfers
        """)]
    reviews = []
    for gold, emitted, clock in [('Transfer dispatched', 'Dispatched', 'dispatched_at'),
                                 ('Transfer received', 'Received', 'received_at')]:
        reviews.append({'gold': gold, 'predicted': emitted, 'source_table': 'transfers', 'clock': clock,
                        'occurrence': '', 'verdict': 'equivalent', 'reason': 'contextually_valid_omission',
                        'justification': 'The request and transfer clock supply the business object and phase.'})
    return {'database_sha256': digest(database), 'timezone': 'UTC', 'queries': [
        {'qid': qid, 'case_table': 'depots', 'rows': rows, 'activity_reviews': reviews}
        for qid in ('explicit', 'implicit')]}


def demo(directory):
    """PURPOSE: Exercise the three stages with a reusable EEG and offline inference.
    INPUT: New example directory. OUTPUT: SQLite and dictionary, snapshot and two extraction receipts.
    """
    directory.mkdir(parents=True, exist_ok=False)
    database = directory/'source.sqlite'
    dictionary = directory/'dictionary.json'
    make_database(database)
    dictionary.write_bytes((FIXTURE/'dictionary.json').read_bytes())
    client = ExampleClient()
    config = DbuConfig(model=HAIKU)
    eeg = prepare_eeg(database, dictionary, build_client=client, config=config, cache=directory/'cache')
    save_eeg(eeg, directory/'eeg')
    eeg = prepare_eeg(database, dictionary, snapshot=directory/'eeg')
    for qid, question in [('explicit', EXPLICIT), ('implicit', IMPLICIT)]:
        result = run(database, question, eeg=eeg, client=client, model=HAIKU, encoder=ExampleEncoder())
        save_release(result, directory/qid, eeg)
        if result['outcome']['status'] != 'accepted':
            raise RuntimeError(f"Example {qid} ended with {result['outcome']['reason']}")
    write(directory/'gold.json', make_gold(database))
    write(directory/'predictions.json', {'receipts': {qid: f'{qid}/receipt.json' for qid in ('explicit', 'implicit')}})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    demo(parser.parse_args().directory)
