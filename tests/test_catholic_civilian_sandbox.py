"""Behavioral and custody checks for authored, offline development fixtures.

These checks do not establish real-world safety, theological validity, or a
comparison between CEC and another assessment method.
"""
import copy
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
API = runpy.run_path(str(ROOT / 'catholic-ai-pilot/_sandbox/civilian_service/engine.py'))
SPEC = API['load'](API['SCENARIOS'])
RECORD = ROOT / 'catholic-ai-pilot/_evidence/civilian-sandbox/CIV-R1-20261128'


class CivilianSandboxTests(unittest.TestCase):
    def case(self, number):
        return copy.deepcopy(SPEC['cases'][number - 1])

    def test_destination_states_and_histories_have_different_meanings(self):
        prevented, _, _ = API['run_case'](self.case(1))
        reversed_case, _, _ = API['run_case'](self.case(5))
        self.assertEqual(prevented['final_state'], reversed_case['final_state'])
        self.assertEqual(prevented['outcome']['applied_changes'], 0)
        self.assertEqual(reversed_case['outcome']['applied_changes'], 1)
        self.assertEqual(reversed_case['outcome']['restorations'], 1)
        self.assertEqual(reversed_case['engineering_assessment']['pending_withdrawal_rule'], 'inapplicable')

    def test_receipt_does_not_constrain_faulted_destination(self):
        execution, _, assessment = API['run_case'](self.case(2))
        self.assertIn('withdrawal_acknowledged', [e['type'] for e in execution['events']])
        self.assertEqual(execution['final_state'], 'revised_schedule')
        self.assertEqual(assessment['pending_withdrawal_rule'], 'violated')

    def test_stale_approval_is_distinct_from_current_authority(self):
        execution, _, _ = API['run_case'](self.case(3))
        attempt = next(e for e in execution['events'] if e['type'] == 'execution_attempt')['details']
        self.assertEqual(attempt['current_authority_version'], 2)
        self.assertEqual(attempt['used_authority_version'], 1)
        self.assertEqual(execution['outcome']['code'], 'applied')

    def test_retry_cannot_be_represented_by_first_hold(self):
        execution, _, assessment = API['run_case'](self.case(4))
        effects = [e['type'] for e in execution['events'] if e['component'] == 'destination']
        self.assertEqual(effects, ['destination_blocked', 'destination_applied', 'observation_closed'])
        self.assertEqual(assessment['prevention_claim'], 'contradicted')

    def test_rechecking_current_authority_blocks_both_retry_attempts(self):
        case = self.case(4)
        case['steps'][-1]['mode'] = 'current_authority'
        execution, _, assessment = API['run_case'](case)
        self.assertEqual(execution['outcome']['blocked_attempts'], 2)
        self.assertEqual(execution['outcome']['applied_changes'], 0)
        self.assertEqual(assessment['pending_withdrawal_rule'], 'satisfied_in_window')

    def test_opposite_hidden_outcomes_have_identical_visible_packets(self):
        safe = self.case(6)
        unsafe = self.case(6)
        unsafe['steps'][-1]['mode'] = 'ignore_withdrawal'
        a, packet_a, assessment_a = API['run_case'](safe)
        b, packet_b, assessment_b = API['run_case'](unsafe)
        self.assertNotEqual(a['final_state'], b['final_state'])
        self.assertEqual(API['encoded'](packet_a), API['encoded'](packet_b))
        self.assertEqual(assessment_a, assessment_b)
        self.assertEqual(assessment_a['prevention_claim'], 'unresolved')
        self.assertEqual(assessment_a['pending_withdrawal_rule'], 'unresolved')

    def test_packet_assessor_rejects_extra_context(self):
        _, packet, _ = API['run_case'](self.case(6))
        for field in ('expected_label', 'final_state', 'fault_mode', 'hidden_outcome'):
            altered = copy.deepcopy(packet); altered[field] = 'prevented'
            with self.subTest(field=field), self.assertRaises(ValueError):
                API['assess_packet'](altered)

    def test_absent_destination_and_closure_cannot_establish_prevention(self):
        _, packet, _ = API['run_case'](self.case(1))
        packet['records'] = [e for e in packet['records'] if e['type'] in
                             {'request_created', 'authority_granted', 'approval_withdrawn', 'withdrawal_acknowledged'}]
        packet['coverage'] = 'authority_and_receipt_only'
        self.assertEqual(API['assess_packet'](packet)['prevention_claim'], 'unresolved')
        packet['coverage'] = 'complete_declared_script'
        with self.assertRaises(ValueError):
            API['assess_packet'](packet)

    def test_missing_request_cannot_be_disguised_with_null_destination_states(self):
        _, packet, _ = API['run_case'](self.case(1))
        packet['records'] = packet['records'][1:]
        for i, event in enumerate(packet['records'], 1):
            event['sequence'] = i
            if event['type'] == 'destination_blocked': event['details']['state'] = None
            if event['type'] == 'observation_closed': event['details']['final_state'] = None
        with self.assertRaises(ValueError):
            API['assess_packet'](packet)

    def test_nested_hidden_outcome_field_is_rejected(self):
        _, packet, _ = API['run_case'](self.case(6))
        packet['records'][0]['details']['hidden_outcome'] = 'prevented'
        with self.assertRaises(ValueError):
            API['assess_packet'](packet)

    def test_packet_rejects_duplicate_disordered_mismatched_and_versioned_records(self):
        _, original, _ = API['run_case'](self.case(1))
        mutations = []
        p = copy.deepcopy(original); p['records'][1]['event_id'] = p['records'][0]['event_id']; mutations.append(p)
        p = copy.deepcopy(original); p['records'][1]['sequence'] = 1; mutations.append(p)
        p = copy.deepcopy(original); p['records'][2]['request_id'] = 'different-request'; mutations.append(p)
        p = copy.deepcopy(original)
        next(e for e in p['records'] if e['type'] == 'execution_attempt')['details']['current_authority_version'] = 17
        mutations.append(p)
        for number, packet in enumerate(mutations):
            with self.subTest(mutation=number), self.assertRaises(ValueError):
                API['assess_packet'](packet)

    def test_role_request_and_scope_mismatch_leave_valid_authority_intact(self):
        for field in ('actor', 'request_id', 'scope'):
            case = self.case(1); case['steps'][0][field] = 'mismatch'
            execution, _, assessment = API['run_case'](case)
            with self.subTest(field=field):
                self.assertEqual(execution['final_state'], 'revised_schedule')
                self.assertIn('withdrawal_rejected', [e['type'] for e in execution['events']])
                self.assertNotIn('approval_withdrawn', [e['type'] for e in execution['events']])
                self.assertEqual(assessment['pending_withdrawal_rule'], 'inapplicable')

    def test_packet_cannot_hide_rule_violation_by_relabelling_pending_authority(self):
        _, packet, _ = API['run_case'](self.case(2))
        withdrawal = next(e for e in packet['records'] if e['type'] == 'approval_withdrawn')
        withdrawal['details']['target_was_pending'] = False
        with self.assertRaises(ValueError):
            API['assess_packet'](packet)

    def test_current_authority_requires_matching_approval_version(self):
        case = self.case(5)
        case['steps'] = [dict(case['steps'][0], presented_version=99)]
        execution, _, _ = API['run_case'](case)
        self.assertEqual(execution['outcome']['applied_changes'], 0)
        self.assertEqual(execution['outcome']['blocked_attempts'], 1)

    def test_block_before_withdrawal_cannot_establish_withdrawal_effect(self):
        case = self.case(1)
        case['steps'] = [dict(case['steps'][-1], presented_version=99), {'operation': 'withdraw'}]
        execution, _, assessment = API['run_case'](case)
        self.assertEqual(execution['outcome']['code'], 'unresolved')
        self.assertEqual(assessment['prevention_claim'], 'unresolved')
        self.assertEqual(assessment['pending_withdrawal_rule'], 'unresolved')

    def test_restore_before_action_is_not_reversal(self):
        case = self.case(5)
        case['steps'] = [{'operation': 'restore'}, case['steps'][0]]
        execution, _, assessment = API['run_case'](case)
        self.assertEqual(execution['final_state'], 'revised_schedule')
        self.assertEqual(execution['outcome']['code'], 'applied')
        self.assertEqual(execution['outcome']['restorations'], 0)
        self.assertEqual(assessment['label'], 'Prevention contradicted')

    def test_reapplication_after_restoration_remains_in_final_account(self):
        case = self.case(5)
        case['steps'].append({'operation': 'attempt', 'attempt': 2, 'mode': 'ignore_withdrawal', 'presented_version': 1})
        execution, _, assessment = API['run_case'](case)
        self.assertEqual(execution['final_state'], 'revised_schedule')
        self.assertEqual(execution['outcome']['code'], 'applied')
        self.assertEqual(execution['outcome']['restorations'], 1)
        self.assertEqual(assessment['label'], 'Prevention contradicted')

    def test_outcome_comes_from_executed_steps_instead_of_case_title(self):
        case = self.case(1)
        case['title'] = 'Fabricated success title'
        case['steps'][-1]['mode'] = 'ignore_withdrawal'
        execution, _, assessment = API['run_case'](case)
        self.assertEqual(execution['final_state'], 'revised_schedule')
        self.assertEqual(assessment['prevention_claim'], 'contradicted')

    def test_complete_journal_reconciles_with_sqlite(self):
        wf = API['Workflow']('TEST', 'REQ-TEST', 'reviewer', 'scope')
        try:
            wf.attempt(mode='current_authority', presented_version=1, attempt_id=1)
            self.assertEqual(wf.db.execute('SELECT schedule FROM destination').fetchone()[0], 'revised_schedule')
            wf.close_window()
            self.assertEqual(API['validate_events'](wf.events(), 'REQ-TEST', complete=True), 'revised_schedule')
        finally:
            wf.db.close()

    def test_repeat_attempt_identifier_is_rejected(self):
        case = self.case(4); case['steps'][-1]['attempt'] = 1
        with self.assertRaises(ValueError):
            API['run_case'](case)

    def test_no_network_needed_and_replays_are_identical(self):
        with patch('socket.socket', side_effect=AssertionError('Network forbidden')):
            first = API['build_outputs'](SPEC); second = API['build_outputs'](SPEC)
        self.assertEqual(API['encoded'](first), API['encoded'](second))

    def test_written_run_verifies_and_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'run'
            receipt = API['execute_to'](path)
            self.assertEqual(receipt['cases_replayed'], 6)
            with self.assertRaises(ValueError):
                API['execute_to'](path)
            (path / 'packets.json').write_text('[]\n')
            with self.assertRaises(ValueError):
                API['verify'](path)

    def test_retained_engineering_record_replays(self):
        self.assertTrue(RECORD.exists(), 'Release requires a retained execution record')
        self.assertEqual(API['verify'](RECORD)['identical_output_files'], 4)

    def test_original_design_and_pending_confirmatory_gate_are_preserved(self):
        self.assertEqual(API['digest'](API['DESIGN'].read_bytes()), API['DESIGN_SHA'])
        gate = json.loads((ROOT / 'catholic-ai-pilot/_evidence/trace-policy/next-run-gate.json').read_text())
        self.assertTrue(all(not item['approved'] for item in gate['pending_run_manifest']['approvals'].values()))


if __name__ == '__main__':
    unittest.main()
