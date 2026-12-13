"""Fail closed on settings that enable a second extraction route."""

from collections.abc import Mapping

from nl2eventlog.common.runtime_input_contract import RuntimeInputError


def require_native_only(legacy_fallback=None):
    """PURPOSE: Reject obsolete Direct extraction settings before a provider request.
    INPUT: A legacy value from the runtime or experiment packet.
    OUTPUT: None for an absent or explicitly false setting. Raises for all other values.
    """
    if legacy_fallback is not None and legacy_fallback is not False:
        raise RuntimeInputError('Direct fallback is unavailable in the Native release')


def native_experiment_options(options=None):
    """PURPOSE: Validate Native launcher options before creating an experiment client.
    INPUT: Per-arm options. Partial Execution and a disabled legacy fallback flag are supported.
    OUTPUT: Keyword arguments for the Native runtime or a typed configuration error.
    """
    if options is None:
        return {'partial_execution': True}
    if not isinstance(options, Mapping) or set(options) - {'partial_execution', 'fallback'}:
        raise RuntimeInputError('Unknown Native experiment options')
    require_native_only(options.get('fallback'))
    partial_execution = options.get('partial_execution', True)
    if not isinstance(partial_execution, bool):
        raise RuntimeInputError('partial_execution must be a Boolean')
    return {'partial_execution': partial_execution}
