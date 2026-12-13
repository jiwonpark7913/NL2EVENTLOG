"""Command-line access to EEG construction and request-time extraction."""

import argparse
import csv
import json
from contextlib import ExitStack
from pathlib import Path

from nl2eventlog.models import open_client
from nl2eventlog.runtime import HAIKU, prepare_eeg, release_public_path, run, save_eeg
from nl2eventlog.step1_understand.eeg_configuration import DbuConfig, load_config
from nl2eventlog.step3_execute.compile_event_log_sql import OUTPUT_COLUMNS


def write_event_artifacts(directory, execution, csv_name):
    """PURPOSE: Write accepted SQL and its event log.
    INPUT: Output directory, execution with SQL and rows, and CSV filename.
    OUTPUT: UTF-8 SQL and CSV files including compiler provenance columns.
    """
    (directory / 'extraction.sql').write_text(execution['sql'] + '\n', encoding='utf-8')
    rows = execution['event_log']
    with (directory / csv_name).open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else list(execution.get('columns', OUTPUT_COLUMNS)))
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    """PURPOSE: Build a reusable EEG or extract an event log from one request.
    INPUT: CLI arguments and environment credentials for the chosen provider.
    OUTPUT: Exit 0 for full success, 3 for published partial results, or 2 for unresolved/failed extraction.
    """
    parser = argparse.ArgumentParser(prog='nl2eventlog', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    build = commands.add_parser('build', help='Build and persist a request-independent EEG')
    query = commands.add_parser('extract', help='Interpret and execute one request using a saved EEG')
    for command in (build, query):
        command.add_argument('--database', required=True, type=Path)
        command.add_argument('--dictionary', required=True, type=Path)
        command.add_argument('--output', required=True, type=Path)
        command.add_argument('--provider', choices=('anthropic', 'openai', 'local'))
        command.add_argument('--model')
    build.add_argument('--config', type=Path)
    build.add_argument('--cache', type=Path)
    query.add_argument('--eeg', required=True, type=Path)
    query.add_argument('--all-or-nothing', action='store_true',
                       help='Require every selected activity to bind before publishing the event log')
    request = query.add_mutually_exclusive_group(required=True)
    request.add_argument('--question')
    request.add_argument('--question-file', type=Path)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error('Output must be a new directory')
    with ExitStack() as stack:
        if args.command == 'build':
            config = load_config(args.config) if args.config else DbuConfig(model=args.model or HAIKU)
            if args.model and args.model != config.model:
                parser.error('--model differs from the EEG configuration')
            client = stack.enter_context(open_client(config.model, args.provider))
            eeg = prepare_eeg(args.database, args.dictionary, build_client=client, config=config, cache=args.cache)
            save_eeg(eeg, args.output)
            status = 'built'
        else:
            question = args.question if args.question is not None else release_public_path(
                args.question_file).read_text(encoding='utf-8').strip()
            model = args.model or HAIKU
            eeg = prepare_eeg(args.database, args.dictionary, snapshot=args.eeg)
            client = stack.enter_context(open_client(model, args.provider))
            result = run(args.database, question, eeg=eeg, client=client, model=model,
                         partial_execution=not args.all_or_nothing, directory=args.output)
            status = result['outcome']['status']
    summary = {'status': status, 'output': str(args.output)}
    print(json.dumps(summary))
    return {'built': 0, 'accepted': 0, 'partial': 3}.get(status, 2)


if __name__ == '__main__':
    raise SystemExit(main())
