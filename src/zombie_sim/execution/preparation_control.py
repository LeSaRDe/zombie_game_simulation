"""Operational cancellation of unpublished work, outside simulation state.

Only the managed runner's eligible permanent termination request may latch this
signal. Policies and rule planners retain their existing, capability-free SDK.
"""
from contextlib import contextmanager
import time


class PreparationCancelled(Exception):
    """Discard an entire unpublished boundary, never a model fallback action."""


class PreparationControl:
    def __init__(self, probe, *, phase_changed=None, poll_interval=0.025):
        self.probe = probe
        self.phase_changed = phase_changed
        self.poll_interval = poll_interval
        self.request_id = None
        self.phase = None
        self._last_poll = float('-inf')
        self._worker_event = None

    def attach_workers(self, event):
        self._worker_event = event
        if self.request_id is not None:
            event.set()

    def report_phase(self, phase):
        self.phase = phase
        if self.phase_changed is not None:
            self.phase_changed(phase, self.request_id)

    def check(self, phase=None, *, force=False):
        if phase is not None:
            self.report_phase(phase)
        now = time.monotonic()
        if self.request_id is None and (force or now-self._last_poll >= self.poll_interval):
            self._last_poll = now
            self.request_id = self.probe()
            if self.request_id is not None and self._worker_event is not None:
                # The event is permanently latched. The terminal runner owns
                # this pool until cleanup; it must never reuse it for new work.
                self._worker_event.set()
        if self.request_id is not None:
            raise PreparationCancelled(self.request_id)

    @contextmanager
    def activate(self, simulation):
        previous = getattr(simulation, '_runtime_preparation_control', None)
        simulation._runtime_preparation_control = self
        event = getattr(simulation, '_runtime_pool_cancel_event', None)
        if event is not None:
            self.attach_workers(event)
        try:
            yield self
        finally:
            simulation._runtime_preparation_control = previous
            projection = getattr(simulation, '_runtime_projection', None)
            if projection is not None:
                projection.__dict__.pop('_preparation_check', None)


def check_preparation(context, phase=None, *, force=False):
    control = getattr(context, '_runtime_preparation_control', None)
    if control is not None:
        control.check(phase, force=force)


def report_phase(context, phase):
    callback = getattr(context, '_runtime_phase_changed', None)
    if callback is not None:
        control = getattr(context, '_runtime_preparation_control', None)
        callback(phase, control.request_id if control is not None else None)


_worker_cancel_event = None


def initialize_preparation_worker(cancel_event):
    from ..interrupts import ignore_worker_sigint
    ignore_worker_sigint()
    global _worker_cancel_event
    _worker_cancel_event = cancel_event


def check_worker_preparation():
    if _worker_cancel_event is not None and _worker_cancel_event.is_set():
        raise PreparationCancelled('Terminated detached preparation')
