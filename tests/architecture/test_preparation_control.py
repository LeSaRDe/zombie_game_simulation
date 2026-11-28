"""I28: abandon whole unpublished boundaries; keep receipts and SDK contracts."""
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import json
import errno
import os
import multiprocessing
import threading
import time
import unittest

from zombie_sim import faults
from zombie_sim.application import RunWorker
from zombie_sim.core.parallel_service import ParallelExecutor
from zombie_sim.engine import Simulation, _policy_call
from zombie_sim.execution.preparation_control import (PreparationControl, PreparationCancelled,
    initialize_preparation_worker, check_worker_preparation)
from zombie_sim.persistence.catalog import SQLiteRunCatalog


_slow_started = None
_slow_release = None


def initialize_slow_worker(cancelled, started, release):
    initialize_preparation_worker(cancelled)
    global _slow_started, _slow_release
    _slow_started, _slow_release = started, release


def uninterruptible_worker(_):
    _slow_started.set()
    _slow_release.wait(5)  # Represents an arbitrary already-entered model call.
    check_worker_preparation()
    return 'must never publish'


class PreparationControlTests(unittest.TestCase):
    def simulation(self, directory, backend='memory', *, mode='model', workers=1):
        sim = Simulation({'agents':[{'id':'a','type':'Human','x':10,'y':10},
                                   {'id':'b','type':'Zombie','x':30,'y':30}],
                          'decision_mode':mode, 'horizon':4,
                          'execution':{'workers':workers, 'parallel_min_agents':1}},
                         history_path=Path(directory)/'run.sqlite', backend=backend)
        self.addCleanup(sim.close)
        sim.run_status = 'PAUSED'
        return sim

    def before(self, sim):
        return (sim._runtime_state.attributes(), sim.state_coordinator.current_world,
                sim.history.runtime_at(), list(sim.events), list(sim.decisions), list(sim.random_draws),
                list(sim._runtime_queue_delta), getattr(sim, '_runtime_prepared_agents', {}))

    def assert_restored(self, sim, before):
        self.assertEqual(sim._runtime_state.attributes(), before[0])
        self.assertIs(sim.state_coordinator.current_world, before[1])
        self.assertEqual(sim.history.runtime_at(), before[2])
        self.assertEqual((list(sim.events), list(sim.decisions), list(sim.random_draws)), before[3:6])
        self.assertEqual(sim._runtime_queue_delta, before[6])
        self.assertEqual(getattr(sim, '_runtime_prepared_agents', {}), before[7])
        self.assertIsNone(getattr(sim, '_runtime_preparation_control', None))
        projection = getattr(sim, '_runtime_projection', None)
        self.assertTrue(projection is None or not hasattr(projection, '_preparation_check'))

    def test_terminal_during_model_discards_all_rows_and_private_memory(self):
        for backend in ('memory','sqlite'):
            with self.subTest(backend=backend), TemporaryDirectory() as directory:
                sim = self.simulation(directory, backend)
                before = self.before(sim)
                pending = []
                def model(task):
                    task[1]['unpublished'] = ['mutated memory']
                    pending.append('terminate-id')
                    return _policy_call(task)
                control = PreparationControl(lambda: pending[0] if pending else None, poll_interval=0)
                with patch('zombie_sim.core.decisions._policy_call', side_effect=model), control.activate(sim):
                    sim.advance_until(1, max_events=1, return_snapshot=False, should_yield=lambda: bool(pending))
                self.assertEqual(len(pending), 1)
                self.assertEqual(control.request_id, 'terminate-id')
                self.assert_restored(sim, before)

    def test_terminal_at_preparation_stages_restores_every_continuation_field(self):
        for backend in ('memory','sqlite'):
            for phase in ('preparing_boundary','preparing_decisions','preparing_observation_tasks','preparing_completions','planning_boundary'):
                with self.subTest(backend=backend,phase=phase), TemporaryDirectory() as directory:
                    completion = phase == 'preparing_completions'
                    sim = self.simulation(directory, backend, mode='scripted' if completion else 'model',
                                          workers=2 if phase=='preparing_observation_tasks' else 1)
                    if completion:
                        sim.submit_intents({'actor':'a','action':'wait','parameters':{'duration':'1'}})
                    before = self.before(sim)
                    pending = []
                    def changed(value, request):
                        if value == phase: pending.append('terminal')
                    control = PreparationControl(lambda: 'terminal' if pending else None, phase_changed=changed, poll_interval=0)
                    with control.activate(sim):
                        sim.advance_until(1, max_events=1, return_snapshot=False)
                    self.assertEqual(control.request_id, 'terminal')
                    self.assert_restored(sim, before)

    def test_cancel_after_completion_materialization_restores_replaced_preparations(self):
        for backend in ('memory','sqlite'):
            with self.subTest(backend=backend), TemporaryDirectory() as directory:
                sim = self.simulation(directory,backend,mode='scripted')
                sim.submit_intents({'actor':'a','action':'wait','parameters':{'duration':'1'}})
                before = self.before(sim); pending = []
                original = sim.services.parallel.prepare_effect_groups
                def effects(*args, **kwargs):
                    result = original(*args, **kwargs)
                    self.assertTrue(sim._runtime_prepared_agents)
                    pending.append('terminal')
                    return result
                control = PreparationControl(lambda: 'terminal' if pending else None,poll_interval=0)
                with patch.object(sim.services.parallel,'prepare_effect_groups',side_effect=effects),control.activate(sim):
                    sim.advance_until(1,max_events=1,return_snapshot=False)
                self.assert_restored(sim,before)

    def test_ordinary_pause_waits_for_whole_batch_without_latching_terminal_signal(self):
        with TemporaryDirectory() as directory:
            sim = self.simulation(directory); calls = []
            def model(task):
                calls.append(task[0]['self_state']['id'])
                return _policy_call(task)
            signal = threading.Event()
            control = PreparationControl(lambda: None,poll_interval=0)
            control.attach_workers(signal)
            with patch('zombie_sim.core.decisions._policy_call',side_effect=model),control.activate(sim):
                sim.advance_until(1,max_events=1,return_snapshot=False,should_yield=lambda: bool(calls))
            self.assertEqual(len(calls),2)
            self.assertEqual(sim.revision,1)
            self.assertFalse(signal.is_set())
            self.assertIsNone(control.request_id)

    def test_terminal_after_planning_discards_detached_plan(self):
        for backend in ('memory','sqlite'):
            with self.subTest(backend=backend), TemporaryDirectory() as directory:
                sim = self.simulation(directory, backend)
                before = self.before(sim); pending = []
                original = sim._runtime_rules.plan
                def plan(*args, **kwargs):
                    result = original(*args, **kwargs)
                    pending.append('terminal')
                    return result
                control = PreparationControl(lambda: 'terminal' if pending else None, poll_interval=0)
                with patch.object(sim._runtime_rules, 'plan', side_effect=plan), control.activate(sim):
                    sim.advance_until(1, return_snapshot=False)
                self.assert_restored(sim, before)

    def test_terminal_during_final_clock_plan_never_leaks_clock_commit(self):
        with TemporaryDirectory() as directory:
            sim = self.simulation(directory, mode='scripted'); before = self.before(sim)
            control = PreparationControl(lambda: 'terminal' if sim.time else None, poll_interval=0)
            with control.activate(sim): sim.advance_until('1/2', return_snapshot=False)
            self.assert_restored(sim, before)

    def test_started_atomic_commit_finishes_and_uncertain_receipt_reconciles(self):
        for backend in ('memory','sqlite'):
            for uncertain in (False,True):
                with self.subTest(backend=backend, uncertain=uncertain), TemporaryDirectory() as directory:
                    sim = self.simulation(directory, backend); pending = []
                    original_hit = faults.hit
                    def hit(point, **details):
                        if point == 'before_history_commit': pending.append('terminal')
                        return original_hit(point, **details)
                    if uncertain: faults.arm('after_history_commit_before_publish', error='EIO')
                    control = PreparationControl(lambda: 'terminal' if pending else None, poll_interval=0)
                    try:
                        with patch('zombie_sim.faults.hit', side_effect=hit), control.activate(sim):
                            sim.advance_until(1, max_events=1, return_snapshot=False, should_yield=lambda: bool(pending))
                    finally: faults.clear()
                    self.assertTrue(pending)
                    self.assertEqual(sim.revision, 1)
                    self.assertEqual(sim.history.revision, 1)
                    self.assertNotEqual(sim.run_status, 'FAILED')

    def test_completed_worker_rows_are_never_returned_as_partial_batch(self):
        for order in ('native','reverse','seeded_shuffle'):
            with self.subTest(order=order), ThreadPoolExecutor(2) as pool:
                started = threading.Event(); release = threading.Event(); pending = threading.Event()
                context = SimpleNamespace()
                control = PreparationControl(lambda: 'terminal' if pending.is_set() else None, poll_interval=0)
                context._runtime_preparation_control = control
                def work(which):
                    if which:
                        started.set(); release.wait(2)
                    return which
                def terminate():
                    started.wait(1); pending.set()
                thread = threading.Thread(target=terminate); thread.start()
                try:
                    with self.assertRaises(PreparationCancelled):
                        ParallelExecutor(context).ordered_results(pool, work, [0,1], completion_order=order)
                    self.assertFalse(release.is_set())
                    self.assertTrue(context._runtime_abandoned_futures)
                    self.assertTrue(any(not future.done() for future in context._runtime_abandoned_futures))
                finally:
                    release.set(); thread.join()

    def test_real_detached_worker_remains_owned_until_safe_cleanup(self):
        spawn = multiprocessing.get_context('spawn')
        cancelled, started, release = spawn.Event(), spawn.Event(), spawn.Event()
        pool = ProcessPoolExecutor(1,mp_context=spawn,initializer=initialize_slow_worker,
                                   initargs=(cancelled,started,release))
        control = PreparationControl(lambda: 'terminal' if started.is_set() else None, poll_interval=0)
        control.attach_workers(cancelled)
        context = SimpleNamespace(_runtime_preparation_control=control)
        try:
            with self.assertRaises(PreparationCancelled):
                ParallelExecutor(context).ordered_results(pool, uninterruptible_worker, [None])
            self.assertTrue(started.is_set())
            self.assertTrue(cancelled.is_set())
            self.assertFalse(release.is_set())
            self.assertFalse(context._runtime_abandoned_futures[0].done())
        finally:
            release.set()
            pool.shutdown(wait=True,cancel_futures=True)
        with self.assertRaises(PreparationCancelled): context._runtime_abandoned_futures[0].result()
        self.assertTrue(cancelled.is_set())  # Never clear/reuse the latched pool.

    def test_inline_model_is_not_unsafely_interrupted_but_its_return_is_discarded(self):
        with TemporaryDirectory() as directory:
            sim = self.simulation(directory); before = self.before(sim)
            pending = threading.Event(); entered = threading.Event(); returned = []
            phases = []
            def model(task):
                entered.set(); time.sleep(.12); returned.append(True)
                return _policy_call(task)
            def terminate(): entered.wait(1); pending.set()
            thread = threading.Thread(target=terminate); thread.start()
            control = PreparationControl(lambda: 'terminal' if pending.is_set() else None,
                                         phase_changed=lambda phase,_: phases.append(phase), poll_interval=0)
            with patch('zombie_sim.core.decisions._policy_call', side_effect=model), control.activate(sim):
                sim.advance_until(1, max_events=1, return_snapshot=False)
            thread.join()
            self.assertEqual(returned, [True]); self.assertIn('waiting_for_model', phases)
            self.assert_restored(sim, before)

    def test_no_control_and_ordinary_boundary_yield_keep_exact_semantics(self):
        for backend in ('memory','sqlite'):
            with self.subTest(backend=backend), TemporaryDirectory() as a, TemporaryDirectory() as b:
                left = self.simulation(a, backend); right = self.simulation(b, backend)
                # Run identities differ intentionally; all semantic records otherwise match.
                left.advance_until(1, max_events=1, return_snapshot=False)
                with PreparationControl(lambda: None).activate(right):
                    right.advance_until(1, max_events=1, return_snapshot=False)
                l, r = left.snapshot(), right.snapshot()
                l.pop('run_id', None); r.pop('run_id', None)
                self.assertEqual(l,r)
                self.assertEqual(list(left.events), list(right.events))
                l, r = left._runtime_state.attributes(), right._runtime_state.attributes()
                # File paths and implementation metadata are operational identity.
                for key in ('history_path',): l.pop(key,None); r.pop(key,None)
                self.assertEqual(l,r)

    def test_fifo_and_generation_revision_guards_remain_authoritative(self):
        with TemporaryDirectory() as directory:
            worker = RunWorker(directory,'run')
            worker.simulation = self.simulation(directory)
            worker.control = {'generation':3,'status':'running','pacing':1}
            worker.journal = SQLiteRunCatalog(Path(directory)/'manager.sqlite')
            self.addCleanup(worker.journal.close)
            with worker.journal: worker.journal.insert_run('run',directory,{},'running',generation=3)
            cases = [('pause',{},None),('terminate',{'generation':2},None),
                     ('terminate',{'revision':9},None),('terminate',{'generation':3,'revision':0},'valid')]
            for index,(operation,request,expected) in enumerate(cases):
                identity = 'valid' if expected else str(index)
                with worker.journal: worker.journal.insert_command(identity,'run',operation,request)
                self.assertEqual(worker.eligible_termination(),expected)
                signal = threading.Event()
                control = PreparationControl(worker.eligible_termination, poll_interval=0)
                control.attach_workers(signal)
                if expected:
                    with self.assertRaises(PreparationCancelled): control.check()
                    self.assertTrue(signal.is_set())
                else:
                    control.check()
                    self.assertFalse(signal.is_set())
                    self.assertIsNone(control.request_id)
                if index == 0:
                    with worker.journal: worker.journal.insert_command('behind','run','terminate',{'generation':3})
                    self.assertIsNone(worker.eligible_termination())
                    with worker.journal: worker.journal.update_command('behind',status='rejected',response={})
                with worker.journal: worker.journal.update_command(identity,status='applied',response={})

    def test_phase_before_indivisible_call_uses_committed_cursor_without_control_ack(self):
        with TemporaryDirectory() as directory:
            worker = RunWorker(directory,'run')
            worker.simulation = self.simulation(directory)
            worker.control = {'generation':3,'status':'running','pacing':1}
            worker.journal = SQLiteRunCatalog(Path(directory)/'manager.sqlite')
            self.addCleanup(worker.journal.close)
            with worker.journal: worker.journal.insert_run('run',directory,{},'running',generation=3)
            worker.simulation.time = 1  # Speculative scheduler time, not committed time.
            worker.publish_phase('preparing_boundary')
            worker.publish_phase('waiting_for_model')  # Must survive the short throttle window.
            row = worker.journal.run('run')
            frontier = json.loads(row['frontier'])
            self.assertEqual(frontier['execution_phase'], 'waiting_for_model')
            self.assertEqual((frontier['revision'],frontier['time']),('0','0'))
            self.assertEqual(row['generation'],3)
            self.assertEqual(worker.simulation.history.command_results(),[])

    def managed_worker(self, directory):
        worker = RunWorker(directory, 'run')
        worker.simulation = self.simulation(directory, mode='scripted')
        worker.control = {'generation':2, 'status':'terminated', 'pacing':1}
        worker.directory = Path(directory)
        worker.journal = SQLiteRunCatalog(Path(directory)/'manager.sqlite')
        self.addCleanup(worker.journal.close)
        worker.lease_file = (Path(directory)/'worker.lock').open('a+')
        self.addCleanup(worker.lease_file.close)
        with worker.journal:
            worker.journal.insert_run('run',directory,{},'terminated',generation=2)
            worker.journal.set_lease('run',os.getpid(),time.time())
        worker.simulation._runtime_phase_changed = worker.publish_phase
        return worker

    def lease_remaining(self, directory):
        journal = SQLiteRunCatalog(Path(directory)/'manager.sqlite',read_only=True)
        try:return journal.lease('run')
        finally:journal.close()

    def test_phase_failure_cannot_skip_cleanup_or_change_terminal_receipt(self):
        from zombie_sim.storage import History
        with TemporaryDirectory() as directory:
            worker = self.managed_worker(directory)
            receipt = {'command_id':'terminal','run_id':'run','status':'applied',
                       'revision':'0','time':'0','generation':2,'run_status':'terminated',
                       'control':dict(worker.control)}
            worker.simulation.history.finish_command(receipt,worker.control)
            with patch.object(worker.journal,'update_run',side_effect=OSError('optional phase unavailable')):
                worker.close()
            self.assertTrue(worker.simulation._closed)
            self.assertTrue(worker.lease_file.closed)
            self.assertTrue(worker._closed)
            self.assertIsNone(self.lease_remaining(directory))
            self.assertEqual(worker._phase_publication_failures,1)
            self.assertEqual(worker._latest_phase_publication_error['phase'],'cleaning_up')
            history = History(Path(directory)/'run.sqlite',read_only=True)
            try:
                self.assertEqual(history.command_result('terminal'),receipt)
                self.assertEqual(history.get_metadata('control_state'),worker.control)
                self.assertEqual(history.revision,0)
            finally:history.close()
            worker.close()  # Completed cleanup is idempotent.

    def test_phase_failures_do_not_change_atomic_decision_or_checkpoint_errors(self):
        with TemporaryDirectory() as directory:
            worker = self.managed_worker(directory); sim = worker.simulation
            path = Path(directory)/'optional-telemetry.json'
            with patch.object(worker,'_publish_phase',side_effect=OSError('optional phase unavailable')):
                sim.advance_until('1/2',return_snapshot=False)
                self.assertEqual(sim.revision,1)
                sim.checkpoint(path)
                self.assertTrue(path.exists())
                faults.arm('after_checkpoint_envelope_before_sidecar_promotion',error='ENOSPC')
                try:
                    with self.assertRaises(OSError) as caught: sim.checkpoint(path)
                    self.assertEqual(caught.exception.errno,errno.ENOSPC)
                finally:faults.clear()
            self.assertGreaterEqual(worker._phase_publication_failures,3)
            self.assertEqual(sim.run_status,'PAUSED')
            worker.close()

    def test_cleanup_attempts_safe_releases_after_each_authoritative_failure(self):
        cases = ('pending','simulation','lease','journal')
        for failure in cases:
            with self.subTest(failure=failure), TemporaryDirectory() as directory:
                worker = self.managed_worker(directory)
                target, method = {'pending':(worker.journal,'pending_commands'),
                                  'simulation':(worker.simulation,'close'),
                                  'lease':(worker.journal,'remove_lease'),
                                  'journal':(worker.journal,'close')}[failure]
                with patch.object(target,method,side_effect=OSError(failure)):
                    with self.assertRaisesRegex(OSError,failure): worker.close()
                self.assertTrue(worker.lease_file.closed)
                self.assertEqual(getattr(worker.simulation,'_closed',False),failure!='simulation')
                self.assertEqual(self.lease_remaining(directory) is not None,failure in {'simulation','lease'})
                if failure!='journal':
                    with self.assertRaises(Exception): worker.journal.run('run')

    def test_cleanup_preserves_first_failure_and_interrupts_after_other_releases(self):
        with TemporaryDirectory() as directory:
            worker = self.managed_worker(directory)
            with patch.object(worker.journal,'pending_commands',side_effect=ValueError('first failure')), \
                 patch.object(worker.journal,'close',side_effect=OSError('later journal failure')):
                with self.assertRaisesRegex(ValueError,'first failure') as caught: worker.close()
            self.assertTrue(worker.simulation._closed)
            self.assertTrue(worker.lease_file.closed)
            self.assertIsNone(self.lease_remaining(directory))
            self.assertTrue(any('later journal failure' in note for note in caught.exception.__notes__))
        with TemporaryDirectory() as directory:
            worker = self.managed_worker(directory)
            with patch.object(worker.journal,'update_run',side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):worker.close()
            self.assertTrue(worker.simulation._closed)
            self.assertTrue(worker.lease_file.closed)
            self.assertIsNone(self.lease_remaining(directory))
            self.assertEqual(worker._phase_publication_failures,0)

    def test_phase_error_diagnostics_are_bounded_and_do_not_hide_probe_errors(self):
        with TemporaryDirectory() as directory:
            worker = self.managed_worker(directory)
            with patch.object(worker,'_publish_phase',side_effect=OSError('x'*2000)):
                for _ in range(3):worker.publish_phase('waiting_for_model')
            self.assertEqual(worker._phase_publication_failures,3)
            self.assertEqual(len(worker._latest_phase_publication_error['message']),1000)
            with patch.object(worker.journal,'pending_commands',side_effect=OSError('authoritative probe unavailable')):
                with self.assertRaisesRegex(OSError,'authoritative probe'):worker.eligible_termination()
            worker.close()

    def test_in_progress_checkpoint_finishes_valid_pair_before_terminal_yield(self):
        with TemporaryDirectory() as directory:
            sim = self.simulation(directory, mode='scripted')
            sim.submit_intents({'actor':'a','action':'wait','parameters':{'duration':'1'}})
            pending = []; phases = []
            original = sim.services.runtime.serialize
            def serialize(*args):
                pending.append('terminal')
                return original(*args)
            sim._runtime_phase_changed = lambda phase,_: phases.append(phase)
            control = PreparationControl(lambda: 'terminal' if pending else None, poll_interval=0)
            checkpoint = Path(directory)/'safe.json'
            with patch.object(sim.services.runtime,'serialize',side_effect=serialize), control.activate(sim):
                sim.checkpoint(checkpoint)
                sim.advance_until(1, return_snapshot=False, should_yield=lambda: bool(pending))
            self.assertTrue(checkpoint.exists()); self.assertTrue(checkpoint.with_suffix('.history.sqlite').exists())
            self.assertIn('publishing_checkpoint',phases)
            self.assertEqual(sim.revision,1); self.assertEqual(sim.time,0)
            with Simulation.restore(checkpoint,history_path=Path(directory)/'restored.sqlite') as restored:
                self.assertEqual(restored.revision,sim.revision)
                self.assertEqual(restored.snapshot(),sim.snapshot())


if __name__ == '__main__': unittest.main()
