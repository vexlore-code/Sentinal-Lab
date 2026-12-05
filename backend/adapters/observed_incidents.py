"""Trace driving commands without importing telemetry into domain code."""

from functools import wraps
from backend.adapters.telemetry import tracer


class ObservedIncidentCommands:
    stages = {
        "get_or_create": "plan.incident",
        "approve": "decide.approve",
        "reject": "decide.reject",
        "execute": "remediate.execute",
        "enqueue": "remediate.enqueue",
        "verify": "verify.recovery",
        "close": "learn.close",
        "edit_action": "decide.edit_plan",
        "correct_attribution": "learn.correction",
    }

    def __init__(self, service):
        object.__setattr__(self, "_service", service)

    def __setattr__(self, name, value):
        setattr(self._service, name, value)

    def __getattr__(self, name):
        value = getattr(self._service, name)
        if name not in self.stages:
            return value

        @wraps(value)
        def observed(*args, **kwargs):
            with tracer.start_as_current_span(self.stages[name]):
                return value(*args, **kwargs)

        return observed


class ObservedGitSaga(ObservedIncidentCommands):
    stages = {
        "start": "git.prepare",
        "advance": "git.advance",
        "reconcile": "git.reconcile",
    }
