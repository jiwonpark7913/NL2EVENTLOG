"""Shared Standard DD forms and controls for the coverage correction."""

from nl2eventlog.step1_understand.detect_and_normalize_timestamps import timestamp_semantic_role
from nl2eventlog.step1_understand.identify_and_classify_entities import _documented_artifact_unit
from nl2eventlog.step1_understand.resolve_activity_meanings import deterministic_meanings


def test_dictionary_documents_what_a_record_identifies():
    """PURPOSE: Distinguish a named work record from a storage-only key.
    INPUT: Standard key and table descriptions. OUTPUT: The business unit only for its own record.
    """
    key = [{'definition': 'Laboratory referral record identifier.'}]
    assert _documented_artifact_unit({'definition': 'Referral records for laboratory work.'}, key)
    assert not _documented_artifact_unit({'definition': 'Audit log of referral records.'}, key)
    assert not _documented_artifact_unit({'definition': 'Records for laboratory work.'}, key)


def test_dictionary_documents_coded_actions_and_qualified_clocks():
    """PURPOSE: Recover literal occurrence descriptions while preserving other temporal roles.
    INPUT: Standard DD prose for clinical observations. OUTPUT: Supported actual action and clock only.
    """
    carrier = {'id': 'C:measurements.action_code',
               'definition': 'Measurement event code. M63 indicates that the sample was weighed. '
                             'M64 indicates that the sample was not measured.'}
    assert deterministic_meanings(carrier, 'M63')['code_meaning'] == 'the sample was weighed'
    assert deterministic_meanings(carrier, 'M64')['status'] == 'unresolved'
    actual = {'definition': 'Date and time of the laboratory observation.'}
    planned = {'definition': 'Date and time of the scheduled laboratory observation.'}
    posting = {'definition': 'Date and time of the database record.'}
    assert timestamp_semantic_role('measurements', ['clock'], actual)['semantic_role'] == 'business_occurrence'
    assert timestamp_semantic_role('measurements', ['clock'], planned)['semantic_role'] == 'scheduled_time'
    assert timestamp_semantic_role('measurements', ['clock'], posting)['semantic_role'] == 'recorded_time'
