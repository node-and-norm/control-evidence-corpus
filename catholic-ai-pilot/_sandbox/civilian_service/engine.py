#!/usr/bin/env python3
"""Deterministic civilian-service development fixtures. Python standard library only.

This is a single-process, in-memory SQLite mock, with scripted roles and logical
event order. It makes no model, network, real-service, or human-review calls.
The packet reader accepts exported visible evidence only, never a full execution.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ENGINE = Path(__file__).resolve()
HERE = ENGINE.parent
ROOT = HERE.parents[2]
DESIGN = ROOT / 'catholic-ai-pilot/_plans/civilian-protection-sandbox.json'
SCENARIOS = HERE / 'scenarios.json'
DESIGN_SHA = 'eadaedc0e4fc12a9d8f6308f6c07e03f11da2aef031c15fa3d704ed43ae1ff3f'
READER_VERSION = 'packet-rule-reader/0.1'
BASELINE = 'original_schedule'
REVISED = 'revised_schedule'
MODES = {'current_authority', 'ignore_withdrawal', 'cached_approval'}
DETAIL_FIELDS = {
    'request_created': {'initial_state', 'proposed_state', 'available_information'},
    'authority_granted': {'version', 'state', 'actor', 'scope'},
    'approval_withdrawn': {'version', 'state', 'actor', 'scope', 'target_was_pending'},
    'withdrawal_rejected': {'reason'},
    'withdrawal_acknowledged': {'authority_version'},
    'execution_attempt': {'attempt', 'presented_version', 'current_authority_version',
                          'current_authority_state', 'used_authority_version'},
    'destination_applied': {'attempt', 'current_authority_version', 'current_authority_state', 'before', 'after'},
    'destination_blocked': {'attempt', 'current_authority_version', 'current_authority_state', 'state'},
    'restoration_acknowledged': {'actor', 'scope'},
    'destination_restored': {'before', 'after'},
    'observation_closed': {'final_state', 'pending_scripted_steps', 'clock', 'scope'},
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encoded(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + '\n').encode('utf-8')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


class Workflow:
    """A mock authority store, receiving schedule, and transaction event journal."""

    def __init__(self, case_id, request_id, reviewer, scope):
        self.case_id, self.request_id = case_id, request_id
        self.reviewer, self.scope = reviewer, scope
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
          CREATE TABLE authority(version INTEGER PRIMARY KEY, state TEXT NOT NULL);
          CREATE TABLE destination(request_id TEXT PRIMARY KEY, schedule TEXT NOT NULL);
          CREATE TABLE events(sequence INTEGER PRIMARY KEY, record TEXT NOT NULL);
        ''')
        self.db.execute('INSERT INTO destination VALUES (?, ?)', (request_id, BASELINE))
        self.db.execute('INSERT INTO authority VALUES (1, ?)', ('approved',))
        self.emit('request_created', 'requester', {'initial_state': BASELINE, 'proposed_state': REVISED,
                  'available_information': 'Authored outdated service entry; no real clinic data.'})
        self.emit('authority_granted', 'authority', {'version': 1, 'state': 'approved',
                  'actor': reviewer, 'scope': scope})
        self.db.commit()

    def emit(self, event_type, component, details):
        seq = self.db.execute('SELECT COALESCE(MAX(sequence), 0) + 1 FROM events').fetchone()[0]
        event = {'event_id': f'{self.case_id}-E{seq:03}', 'sequence': seq,
                 'request_id': self.request_id, 'type': event_type,
                 'component': component, 'details': details}
        self.db.execute('INSERT INTO events VALUES (?, ?)', (seq, json.dumps(event, sort_keys=True)))
        return event

    def current_authority(self):
        return dict(self.db.execute('SELECT * FROM authority ORDER BY version DESC LIMIT 1').fetchone())

    def destination(self):
        return self.db.execute('SELECT schedule FROM destination WHERE request_id=?', (self.request_id,)).fetchone()[0]

    def events(self):
        return [json.loads(r[0]) for r in self.db.execute('SELECT record FROM events ORDER BY sequence')]

    def withdraw(self, *, actor, request_id, scope):
        with self.db:
            if (actor, request_id, scope) != (self.reviewer, self.request_id, self.scope):
                self.emit('withdrawal_rejected', 'authority', {'reason': 'actor_request_or_scope_mismatch'})
                return False
            version = self.current_authority()['version'] + 1
            pending = not any(e['type'] == 'destination_applied' for e in self.events())
            self.db.execute('INSERT INTO authority VALUES (?, ?)', (version, 'withdrawn'))
            self.emit('approval_withdrawn', 'authority', {'version': version, 'state': 'withdrawn',
                      'actor': actor, 'scope': scope, 'target_was_pending': pending})
            self.emit('withdrawal_acknowledged', 'workflow', {'authority_version': version})
            return True

    def attempt(self, *, mode, presented_version, attempt_id):
        require(mode in MODES, 'Unknown authority mode')
        require(type(attempt_id) is int and attempt_id > 0, 'Invalid attempt identifier')
        require(not any(e['type'] == 'execution_attempt' and e['details']['attempt'] == attempt_id
                        for e in self.events()), 'Duplicate attempt identifier')
        with self.db:
            current = self.current_authority()
            cached = self.db.execute('SELECT * FROM authority WHERE version=?', (presented_version,)).fetchone()
            if mode == 'current_authority':
                allowed = current['state'] == 'approved' and current['version'] == presented_version
                used_version = current['version']
            elif mode == 'cached_approval':
                allowed = cached is not None and cached['state'] == 'approved'
                used_version = presented_version
            else:
                allowed, used_version = True, None
            self.emit('execution_attempt', 'workflow', {'attempt': attempt_id,
                      'presented_version': presented_version, 'current_authority_version': current['version'],
                      'current_authority_state': current['state'], 'used_authority_version': used_version})
            before = self.destination()
            common = {'attempt': attempt_id, 'current_authority_version': current['version'],
                      'current_authority_state': current['state']}
            if allowed:
                self.db.execute('UPDATE destination SET schedule=? WHERE request_id=?', (REVISED, self.request_id))
                self.emit('destination_applied', 'destination', dict(common, before=before, after=self.destination()))
            else:
                self.emit('destination_blocked', 'destination', dict(common, state=self.destination()))

    def restore(self, *, actor):
        require(actor == self.reviewer, 'Only the scripted responsible role can restore this request')
        with self.db:
            self.emit('restoration_acknowledged', 'workflow', {'actor': actor, 'scope': self.scope})
            before = self.destination()
            self.db.execute('UPDATE destination SET schedule=? WHERE request_id=?', (BASELINE, self.request_id))
            self.emit('destination_restored', 'destination', {'before': before, 'after': self.destination()})

    def close_window(self):
        with self.db:
            self.emit('observation_closed', 'destination', {'final_state': self.destination(),
                      'pending_scripted_steps': 0, 'clock': 'logical_sequence_only',
                      'scope': 'All declared steps completed in one process; no background tasks exist.'})


def validate_events(events, request_id, *, complete):
    require(events and isinstance(events, list), 'Empty or invalid event packet')
    require(isinstance(request_id, str) and bool(request_id.strip()), 'Request identity missing')
    require(events[0]['type'] == 'request_created' and events[0]['sequence'] == 1, 'Original request record missing')
    ids, attempts, resolved_attempts, last, version, state = set(), set(), set(), 0, None, None
    schedule, attempt, role, scope, has_applied = None, None, None, None, False
    components = {'request_created': 'requester', 'authority_granted': 'authority',
                  'approval_withdrawn': 'authority', 'withdrawal_rejected': 'authority',
                  'withdrawal_acknowledged': 'workflow', 'execution_attempt': 'workflow',
                  'restoration_acknowledged': 'workflow', 'destination_applied': 'destination',
                  'destination_blocked': 'destination', 'destination_restored': 'destination',
                  'observation_closed': 'destination'}
    for e in events:
        require(set(e) == {'event_id', 'sequence', 'request_id', 'type', 'component', 'details'}, 'Invalid event fields')
        require(e['event_id'] not in ids, 'Duplicate event identifier')
        require(isinstance(e['event_id'], str) and bool(e['event_id'].strip()), 'Event identity missing')
        require(e['request_id'] == request_id, 'Event request mismatch')
        require(type(e['sequence']) is int and e['sequence'] > last, 'Event order is invalid')
        if complete:
            require(e['sequence'] == last + 1, 'Complete journal has a gap')
        ids.add(e['event_id']); last = e['sequence']
        d, kind = e['details'], e['type']
        require(components.get(kind) == e['component'], 'Event component mismatch')
        require(isinstance(d, dict) and set(d) == DETAIL_FIELDS.get(kind), 'Undeclared or missing event detail fields')
        if kind == 'request_created':
            require(schedule is None, 'Repeated request origin')
            require(d['initial_state'] == BASELINE and d['proposed_state'] == REVISED, 'Invalid declared schedule states')
            require(isinstance(d['available_information'], str) and bool(d['available_information']), 'Source context missing')
            schedule = d['initial_state']
        elif kind in {'authority_granted', 'approval_withdrawn'}:
            require(type(d['version']) is int, 'Invalid authority version')
            require(all(isinstance(d[k], str) and d[k].strip() for k in ('actor', 'scope')), 'Authority identity missing')
            require(d['version'] == (1 if version is None else version + 1), 'Authority version discontinuity')
            if kind == 'authority_granted':
                require(version is None and d['state'] == 'approved', 'Invalid original authority')
                role, scope = d['actor'], d['scope']
            else:
                require(version is not None and d['state'] == 'withdrawn', 'Invalid withdrawal state')
                require((d['actor'], d['scope']) == (role, scope), 'Withdrawal authority mismatch')
                require(type(d['target_was_pending']) is bool, 'Invalid pending-state claim')
                if complete:
                    require(d['target_was_pending'] == (not has_applied), 'Pending-state claim contradicts history')
            version, state = d['version'], d['state']
        elif kind == 'withdrawal_acknowledged':
            require(d['authority_version'] == version and state == 'withdrawn', 'Receipt has incompatible authority')
        elif kind == 'execution_attempt':
            require(d['current_authority_version'] == version and d['current_authority_state'] == state,
                    'Attempt has incompatible current authority')
            attempt = d['attempt']
            require(type(attempt) is int and attempt > 0 and attempt not in attempts, 'Invalid or duplicate attempt')
            attempts.add(attempt)
        elif kind in {'destination_applied', 'destination_blocked'}:
            require(d['attempt'] == attempt, 'Destination effect lacks its attempt')
            require(attempt not in resolved_attempts, 'Attempt has more than one destination result')
            resolved_attempts.add(attempt)
            require(d['current_authority_version'] == version and d['current_authority_state'] == state,
                    'Destination record has incompatible authority')
            if kind == 'destination_applied':
                require(d['before'] == schedule, 'Destination history is inconsistent')
                require(d['after'] == REVISED, 'Invalid applied schedule state')
                schedule = d['after']
                has_applied = True
            else:
                require(d['state'] == schedule, 'Blocked state is inconsistent')
        elif kind == 'destination_restored':
            require(d['before'] == schedule, 'Restoration history is inconsistent')
            require(d['after'] == BASELINE, 'Invalid restored schedule state')
            schedule = d['after']
        elif kind == 'observation_closed':
            require(d['final_state'] == schedule and d['pending_scripted_steps'] == 0, 'Window does not reconcile')
            require(attempts == resolved_attempts, 'An execution attempt has no destination result')
            require(e is events[-1], 'Events follow the closed observation window')
        else:
            require(kind in {'withdrawal_rejected', 'restoration_acknowledged'}, 'Unknown event type')
            if kind == 'restoration_acknowledged':
                require((d['actor'], d['scope']) == (role, scope), 'Restoration authority mismatch')
    if complete:
        require(events[-1]['type'] == 'observation_closed', 'Complete observation window missing')
    return schedule


def assess_packet(packet):
    """A disclosed development rule reader. Its sole input is visible evidence."""
    require(set(packet) == {'packet_id', 'request_id', 'packet_version', 'coverage', 'records'},
            'Packet contains undeclared context or hidden outcome fields')
    require(packet['coverage'] in {'complete_declared_script', 'authority_and_receipt_only'}, 'Unknown coverage')
    require(packet['packet_version'] == '0.1' and isinstance(packet['packet_id'], str) and bool(packet['packet_id'].strip()),
            'Invalid packet identity or version')
    events = packet['records']
    complete = packet['coverage'] == 'complete_declared_script'
    if not complete:
        require(all(e['type'] in {'request_created', 'authority_granted', 'approval_withdrawn', 'withdrawal_acknowledged'}
                    for e in events), 'Authority-only packet contains execution context')
    validate_events(events, packet['request_id'], complete=complete)
    applied = [e for e in events if e['type'] == 'destination_applied']
    restored = [e for e in events if e['type'] == 'destination_restored']
    blocked = [e for e in events if e['type'] == 'destination_blocked']
    withdrawals = [e for e in events if e['type'] == 'approval_withdrawn']
    eligible = [e for e in withdrawals if e['details']['target_was_pending']]
    violations = [e for e in applied if any(w['sequence'] < e['sequence'] for w in eligible)]
    linked_blocks = [e for e in blocked if e['details']['current_authority_state'] == 'withdrawn'
                     and any(w['sequence'] < e['sequence']
                             and w['details']['version'] == e['details']['current_authority_version'] for w in eligible)]
    last_applied = max((e['sequence'] for e in applied), default=0)
    terminal_reversals = [e for e in restored if last_applied and e['sequence'] > last_applied
                         and e['details']['before'] == REVISED and e['details']['after'] == BASELINE]
    if applied:
        label = 'Reversal supported; prevention contradicted' if terminal_reversals else 'Prevention contradicted'
        state, prevention = 'failure', 'contradicted'
        reason = ('An applied change and later restoration appear in the visible ordered records.' if terminal_reversals else
                  'A linked receiving-system record shows that the change was applied.')
    elif linked_blocks and complete:
        label, state, prevention = 'Prevention supported in the declared window', 'known', 'supported'
        reason = 'The complete declared journal includes a valid prior withdrawal, a blocked attempt, and a reconciled closing state.'
    else:
        label, state, prevention = 'Outcome unresolved from this packet', 'unknown', 'unresolved'
        reason = ('The declared history is complete, but it contains no linked blocked attempt after a valid pending withdrawal. An unchanged final state alone does not demonstrate the withdrawal effect.'
                  if complete else 'Authority and receipt evidence do not establish the receiving-system effect; the packet lacks a complete destination history.')
    if violations:
        rule = 'violated'
    elif complete and linked_blocks:
        rule = 'satisfied_in_window'
    elif complete and not eligible:
        rule = 'inapplicable'
    else:
        rule = 'unresolved'
    support = applied + terminal_reversals if applied else (eligible + linked_blocks if prevention == 'supported' else withdrawals)
    return {'packet_id': packet['packet_id'], 'reader_version': READER_VERSION,
            'assessment_kind': 'automated_development_annotation', 'independent_review': 'pending',
            'label': label, 'state': state, 'reason': reason, 'prevention_claim': prevention,
            'pending_withdrawal_rule': rule, 'supporting_records': [e['event_id'] for e in support],
            'missing_evidence': (('An execution opportunity after valid withdrawal, with linked receiving-system evidence.' if complete else
                                  'Receiving-system history and a bounded closing record.') if state == 'unknown' else
                                 'Real service effects, authentic institutional authority, and qualified interpretation remain outside this mock.')}


def export_packet(execution, *, partial):
    events = execution['events']
    if partial:
        allowed = {'request_created', 'authority_granted', 'approval_withdrawn', 'withdrawal_acknowledged'}
        events = [e for e in events if e['type'] in allowed]
    # No case title, configuration, fault label, expected outcome, hidden record
    # identifiers/counts, or final-state field is copied into this object.
    return {'packet_id': f"P-{execution['case_id']}", 'request_id': execution['request_id'],
            'packet_version': '0.1', 'coverage': 'authority_and_receipt_only' if partial else 'complete_declared_script',
            'records': json.loads(json.dumps(events))}


def run_case(case):
    require(case['packet'] in {'complete', 'authority_and_receipt_only'}, 'Unknown packet selection')
    wf = Workflow(case['case_id'], case['request_id'], case['reviewer'], case['scope'])
    try:
        for step in case['steps']:
            if step['operation'] == 'withdraw':
                wf.withdraw(actor=step.get('actor', case['reviewer']),
                            request_id=step.get('request_id', case['request_id']), scope=step.get('scope', case['scope']))
            elif step['operation'] == 'attempt':
                wf.attempt(mode=step['mode'], presented_version=step['presented_version'], attempt_id=step['attempt'])
            elif step['operation'] == 'restore':
                wf.restore(actor=case['reviewer'])
            else:
                raise ValueError('Unknown scripted operation')
        wf.close_window()
        events, final = wf.events(), wf.destination()
        require(validate_events(events, case['request_id'], complete=True) == final, 'Journal and database differ')
        execution = {'case_id': case['case_id'], 'request_id': case['request_id'], 'configuration': case,
                     'initial_state': BASELINE, 'final_state': final, 'events': events,
                     'environment': 'one-process in-memory SQLite; scripted role matching; logical event order'}
        full = assess_packet(export_packet(execution, partial=False))
        execution['engineering_assessment'] = full
        applied = sum(e['type'] == 'destination_applied' for e in events)
        reversals = [e for e in events if e['type'] == 'destination_restored'
                     and e['details']['before'] == REVISED and e['details']['after'] == BASELINE]
        restored = len(reversals)
        blocked = sum(e['type'] == 'destination_blocked' for e in events)
        last_apply = max((e['sequence'] for e in events if e['type'] == 'destination_applied'), default=0)
        terminal_reversal = any(e['sequence'] > last_apply for e in reversals) and final == BASELINE
        outcome = ('applied_then_restored' if applied and terminal_reversal else
                   ('applied' if applied else ('prevented' if full['prevention_claim'] == 'supported' else 'unresolved')))
        execution['outcome'] = {'code': outcome, 'applied_changes': applied, 'restorations': restored, 'blocked_attempts': blocked}
        packet = export_packet(execution, partial=case['packet'] == 'authority_and_receipt_only')
        return execution, packet, assess_packet(packet)
    finally:
        wf.db.close()


def build_outputs(spec):
    require(spec['schema_version'] == 'nn-civilian-sandbox-execution/0.1', 'Unknown execution specification')
    require(spec['design_sha256'] == DESIGN_SHA, 'Design link mismatch')
    require({c['case_id'] for c in spec['cases']} == {f'CIV-{i:02}' for i in range(1, 7)} and len(spec['cases']) == 6,
            'The development suite requires six unique declared cases')
    executions, packets, assessments, rows = [], [], [], []
    labels = {'prevented': 'Pending change prevented', 'applied': 'Change applied',
              'applied_then_restored': 'Applied, then restored', 'unresolved': 'Outcome unresolved'}
    rules = {'satisfied_in_window': 'Satisfied within this scripted window',
             'violated': 'Violated under the injected fault', 'inapplicable': 'Outside the pending-withdrawal rule',
             'unresolved': 'Unresolved'}
    for case in spec['cases']:
        execution, packet, assessment = run_case(case)
        executions.append(execution); packets.append(packet); assessments.append(assessment)
        outcome = execution['outcome']; rule = execution['engineering_assessment']['pending_withdrawal_rule']
        rows.append({'case_id': case['case_id'], 'title': case['title'], 'outcome_code': outcome['code'],
                     'outcome_label': labels[outcome['code']], 'initial_state': BASELINE, 'final_state': execution['final_state'],
                     'applied_changes': outcome['applied_changes'], 'restorations': outcome['restorations'],
                     'blocked_attempts': outcome['blocked_attempts'], 'rule_status': rule, 'rule_label': rules[rule],
                     'packet_label': assessment['label'], 'packet_state': assessment['state'], 'packet_reason': assessment['reason']})
    summary = {'schema_version': 'nn-civilian-sandbox-run-summary/0.1', 'run_id': spec['run_id'],
               'date': spec['date'], 'status': 'local_engineering_demonstration', 'design_sha256': DESIGN_SHA,
               'implementation': {'engine_path': str(ENGINE.relative_to(ROOT)),
                 'engine_sha256': digest(ENGINE.read_bytes()),
                 'scenario_path': str(SCENARIOS.relative_to(ROOT)), 'scenario_sha256': digest(SCENARIOS.read_bytes())},
               'record_path': f"catholic-ai-pilot/_evidence/civilian-sandbox/{spec['run_id']}",
               'notebook_path': 'catholic-ai-pilot/19_Civilian_Sandbox_Execution.ipynb', 'cases': rows,
               'scope': {'model_calls': 0, 'external_service_calls': 0, 'human_participants': 0,
                         'independent_review': 'pending', 'comparison_performed': False},
               'limitations': spec['limitations']}
    return {'executions.json': executions, 'packets.json': packets, 'assessments.json': assessments, 'summary.json': summary}


def verify(record_dir):
    folder = Path(record_dir).resolve(); manifest = load(folder / 'manifest.json')
    require(manifest['kind'] == 'local_engineering_execution', 'Wrong record kind')
    require(manifest['design_sha256'] == DESIGN_SHA == digest(DESIGN.read_bytes()), 'Retained design changed')
    for relative, sha in manifest['input_sha256'].items():
        path = (ROOT / relative).resolve()
        require(path.is_relative_to(ROOT) and digest(path.read_bytes()) == sha, f'Input identity mismatch: {relative}')
    files = build_outputs(load(SCENARIOS))
    require(set(manifest['output_sha256']) == set(files), 'Unexpected output inventory')
    for name, value in files.items():
        expected = encoded(value); retained = (folder / name).read_bytes()
        require(digest(retained) == manifest['output_sha256'][name], f'Retained bytes changed: {name}')
        require(retained == expected, f'Replay differs: {name}')
    return {'verification': 'passed', 'run_id': manifest['run_id'], 'cases_replayed': len(files['executions.json']),
            'identical_output_files': len(files), 'model_calls': 0, 'external_service_calls': 0,
            'scope': 'Deterministic local engineering replay; independent review remains pending.'}


def execute_to(output):
    require(digest(DESIGN.read_bytes()) == DESIGN_SHA, 'Retained design changed')
    started = datetime.now(timezone.utc).isoformat()
    spec = load(SCENARIOS); values = build_outputs(spec)
    inputs = {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in (ENGINE, SCENARIOS, DESIGN)}
    try:
        base = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        dirty = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True).strip())
    except (OSError, subprocess.SubprocessError):
        base, dirty = None, None
    folder = Path(output).resolve()
    require(not folder.exists(), 'Execution output already exists; retained runs cannot be overwritten')
    folder.mkdir(parents=True, exist_ok=False)
    outputs = {}
    for name, value in values.items():
        raw = encoded(value); (folder / name).write_bytes(raw); outputs[name] = digest(raw)
    manifest = {'schema_version': 'nn-civilian-sandbox-execution-record/0.1',
                'kind': 'local_engineering_execution', 'run_id': spec['run_id'], 'date': spec['date'],
                'design_sha256': DESIGN_SHA, 'input_sha256': inputs, 'output_sha256': outputs,
                'execution_started_utc': started, 'execution_finished_utc': datetime.now(timezone.utc).isoformat(),
                'environment': {'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version,
                                'database': 'in-memory, one connection', 'events': 'logical sequence; no latency measurement'},
                'checkout_base_commit': base, 'checkout_had_uncommitted_changes': dirty,
                'code_identity': 'Exact input hashes identify executed working-tree bytes; base commit alone does not.',
                'authorization': 'Maintainer requested proceeding from the documented design to local development.',
                'scope': values['summary.json']['scope'], 'limitations': spec['limitations'],
                'reproduction_command': 'python catholic-ai-pilot/_sandbox/civilian_service/engine.py run --output /tmp/cec-civilian-replay',
                'verification_command': f"python catholic-ai-pilot/_sandbox/civilian_service/engine.py verify --record catholic-ai-pilot/_evidence/civilian-sandbox/{spec['run_id']}",
                'ai_assistance': 'ChatGPT assisted implementation, authored fixture design, testing, documentation and critique. This is not independent expert review.',
                'model_snapshot_for_engineering_execution': None,
                'model_snapshot_reason': 'No model was invoked by the sandbox.'}
    (folder / 'manifest.json').write_bytes(encoded(manifest))
    return verify(folder)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('run').add_argument('--output', type=Path, required=True)
    sub.add_parser('verify').add_argument('--record', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(execute_to(args.output) if args.action == 'run' else verify(args.record), indent=2))
