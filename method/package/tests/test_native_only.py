"""Exercise the public runtime and CLI failure paths without provider traffic."""

from importlib import import_module
from types import SimpleNamespace

import pytest

from nl2eventlog import runtime
from nl2eventlog.common.runtime_input_contract import RuntimeInputError


@pytest.mark.parametrize('setting', [True, 'F3', {'enabled': True}, object(), 0])
def test_runtime_rejects_enabled_legacy_settings_before_io(monkeypatch, setting):
    """PURPOSE: Reject old opt-ins before validating inputs or opening clients.
    INPUT: Poisoned I/O boundary and an enabled legacy setting.
    OUTPUT: The Native policy rejects each value before the boundary runs.
    """
    monkeypatch.setattr(runtime, 'release_public_path', lambda *_: pytest.fail('input opened'))
    with pytest.raises(RuntimeInputError, match='Direct fallback'):
        runtime.run(None, None, eeg=None, client=None, model='test', fallback=setting)


@pytest.mark.parametrize('legacy_disabled', [False, None])
def test_failed_native_interpretation_never_calls_direct_sql(monkeypatch, tmp_path, legacy_disabled):
    """PURPOSE: Keep a Native failure terminal even when a transport is supplied.
    INPUT: Verified DB identity and a saved-shaped unresolved Stage 2 outcome.
    OUTPUT: No SQL or provider call, and the Native unresolved outcome is preserved.
    """
    database = tmp_path / 'fixture.sqlite'
    database.touch()
    monkeypatch.setattr(runtime, 'database_fingerprint', lambda _: 'db')
    eeg = SimpleNamespace(index=None, identity={
        'database_fingerprint': 'db', 'database_sha256': runtime.digest(database),
    })
    native = {'status': 'unresolved', 'reason': 'unbound_selection', 'rows': [], 'sql': None, 'pi': None}
    monkeypatch.setattr(runtime, 'interpret_prepared', lambda *a, **k: {
        'outcome': native.copy(), 'calls': [], 'usage': [],
    })

    class NoProvider:
        """Raise on any attempted use of an online transport."""
        effort = None

        def __getattr__(self, name):
            """PURPOSE: Detect an unexpected provider attribute access.
            INPUT: Requested client attribute. OUTPUT: Immediate test failure.
            """
            pytest.fail(f'provider used after failure: {name}')

    result = runtime.run(database, 'Extract the requested log', eeg=eeg, client=NoProvider(),
                         model='test', fallback=legacy_disabled)
    assert result['outcome']['status'] == 'unresolved'
    assert result['outcome']['rows'] == [] and result['outcome']['sql'] is None
    assert result['release']['extraction_policy'] == 'native_only'
    assert 'fallback' not in result


def test_cli_rejects_legacy_flag_before_opening_transport(monkeypatch, tmp_path):
    """PURPOSE: Reject archived CLI opt-ins before clients or outputs are opened.
    INPUT: Otherwise syntactically complete extraction flags with --direct-fallback.
    OUTPUT: Argument validation failure and no output directory.
    """
    cli = import_module('nl2eventlog.__main__')
    monkeypatch.setattr(cli, 'open_client', lambda *_: pytest.fail('transport opened'))
    out = tmp_path / 'result'
    with pytest.raises(SystemExit) as error:
        cli.main(['extract', '--database', 'db', '--dictionary', 'dd', '--eeg', 'eeg',
                  '--output', str(out), '--question', 'query', '--direct-fallback', 'manifest'])
    assert error.value.code == 2 and not out.exists()


def test_packet_preflight_rejects_alternate_recovery_routes():
    """PURPOSE: Fail before a registered launcher can enable hidden bypass flags.
    INPUT: Default, Native Partial and obsolete bypass options.
    OUTPUT: Only validated Partial Execution reaches the runtime.
    """
    from nl2eventlog.native_policy import native_experiment_options

    assert native_experiment_options() == {'partial_execution': True}
    assert native_experiment_options({'partial_execution': False, 'fallback': False}) == {
        'partial_execution': False,
    }
    for options in (
        {'fallback': True}, {'direct_fallback': True}, {'universal_fallback': 'F3'},
        {'recover_with_generated_sql': True}, {'partial_execution': 'false'},
    ):
        with pytest.raises(RuntimeInputError):
            native_experiment_options(options)
