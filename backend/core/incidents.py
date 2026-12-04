"""Driving incident commands, independent of FastAPI and SQLite."""
from copy import deepcopy
from backend.core.lifecycle import IncidentError, transition
from backend.core.planning import build_incident, public_incident


class IncidentService:
    def __init__(self, store, policy, clock, remediation=None):
        self.store, self.policy, self.clock, self.remediation = store, policy, clock, remediation

    def event(self, tx, incident, kind, note, before=None, after=None, actor='system', role='platform', record_id=None):
        tx.append(incident['incident_id'], {'event_type': kind, 'at': self.clock.now(), 'actor': actor, 'role': role,
                  'record_id': record_id or incident['incident_id'], 'note': note, 'before': before, 'after': after})

    def get_or_create(self, fixture, evaluation, attribution, impact):
        with self.store.transaction() as tx:
            incident = tx.find_scenario(fixture.scenario)
            if incident:
                return public_incident(incident)
            incident = build_incident(fixture, evaluation, attribution, impact, self.policy)
            desired = incident['status']
            incident['status'] = 'DETECTED'
            tx.save(incident)
            self.event(tx, incident, 'incident_detected', fixture.title, after={'status': 'DETECTED'})
            transition(incident, 'ATTRIBUTING')
            self.event(tx, incident, 'indicator_computed', 'Computed from measured user-visible requests; exclusions applied.',
                       before={'status': 'DETECTED'}, after={**incident['_indicator'], 'status': 'ATTRIBUTING'})
            outcome = attribution.status
            transition(incident, outcome)
            self.event(tx, incident, 'cause_attributed' if outcome == 'ATTRIBUTED' else 'cause_declined', attribution.summary,
                       before={'status': 'ATTRIBUTING'}, after={'status': outcome, 'evidence': incident['_attribution']['evidence']})
            self.event(tx, incident, 'severity_changed', impact['severity']['reason'], after=impact['severity'])
            if outcome == 'ATTRIBUTED':
                transition(incident, 'PLANNING')
            self.event(tx, incident, 'plan_proposed', 'Configured recovery ladder, least to most invasive.',
                       after={'status': incident['status'], 'actions': incident['plan']['actions']})
            if desired == 'ESCALATED':
                transition(incident, 'ESCALATED')
                incident['evidence_bundle'] = self.evidence_bundle(incident)
                self.event(tx, incident, 'incident_escalated', 'A self-healing owner would overwrite the proposed fix; recommend a Git revert PR.',
                           before={'status': 'PLANNING'}, after={'status': 'ESCALATED', 'evidence_bundle': incident['evidence_bundle']})
            elif desired == 'AWAITING_APPROVAL':
                transition(incident, 'AWAITING_APPROVAL')
                for action in incident['plan']['actions']:
                    if action['decision'] == 'HELD_FOR_APPROVAL':
                        self.event(tx, incident, 'approval_requested', action['reason'],
                                   after={'status': incident['status'], 'evidence': action['evidence']}, record_id=action['action_id'])
            tx.save(incident)
            return public_incident(incident)

    def evidence_bundle(self, incident):
        return {'attribution': incident['_attribution'], 'impact': incident['_impact'],
                'plan': deepcopy(incident['plan']), 'verification': incident.get('verification'),
                'simulation': 'simulated'}

    def _get(self, tx, incident_id):
        incident = tx.get(incident_id)
        if incident is None:
            raise IncidentError('NOT_FOUND', f"Incident '{incident_id}' was not found.", 404)
        return incident

    def get(self, incident_id):
        with self.store.transaction() as tx:
            return public_incident(self._get(tx, incident_id))

    def history(self, incident_id):
        with self.store.transaction() as tx:
            self._get(tx, incident_id)
            return tx.events(incident_id)

    def command(self, incident_id, operation, actor='system', role='platform', record_id=None):
        failure = None
        with self.store.transaction() as tx:
            before = self._get(tx, incident_id)
            incident = deepcopy(before)
            try:
                with tx.operation():
                    result = operation(tx, incident)
                    tx.save(incident)
            except IncidentError as error:
                failure = error
                self.event(tx, before, 'transition_refused', error.message,
                           before={'status': before['status']}, after={'status': before['status'], 'code': error.code},
                           actor=actor, role=role, record_id=record_id)
        if failure:
            raise failure
        return result

    def change_state(self, incident_id, destination):
        def operation(tx, incident):
            previous = incident['status']
            transition(incident, destination)
            self.event(tx, incident, 'state_changed', f'Moved to {destination}.', before={'status': previous}, after={'status': destination})
            return public_incident(incident)
        return self.command(incident_id, operation)
