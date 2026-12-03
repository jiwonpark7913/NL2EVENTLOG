"""Score a registered reference cohort and saved predictions without inference."""

import argparse
from pathlib import Path

from nl2eventlog.common.artifacts import read, write
from nl2eventlog.evaluation.scoring import evaluate


def main(argv=None):
    """PURPOSE: Run independent offline evaluation on saved results.
    INPUT: SQLite, Gold manifest, prediction path manifest and optional saved EEG.
    OUTPUT: JSON score report and a successful exit on completed evaluation.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('database', 'gold', 'predictions', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--graph', type=Path)
    args = parser.parse_args(argv)
    predictions = read(args.predictions)
    receipts = {qid: read(args.predictions.parent/path) for qid, path in predictions['receipts'].items()}
    result = evaluate(args.database, args.gold, receipts, graph=read(args.graph) if args.graph else None,
                      construction=predictions.get('construction'))
    write(args.output, result)


if __name__ == '__main__':
    main()
