"""Versioned defaults for provider settings and interpretation."""

from pathlib import Path

from nl2eventlog.common.artifacts import read

RUNTIME_SETTINGS = Path(__file__).with_name('configs') / 'runtime.json'
SETTINGS = read(RUNTIME_SETTINGS)
INTERPRETATION = SETTINGS['interpretation']
IMPLICIT_CASE = SETTINGS['implicit_case']
