"""Dated read projections retain detached SDK values and extension semantics."""
from copy import deepcopy
from fractions import Fraction
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from zombie_sim.domain import make_agent
from zombie_sim.game_rules.continuous import ContinuousEvolution
from zombie_sim.game_rules.observations import ObservationBuilder
from zombie_sim.game_rules.session import ReadProjection
from zombie_sim.state_management import WorldAggregate


def source():
    return {'run_id': 'reads', 'revision': 0, 'time': '0',
            'world': {'length': 100, 'width': 100},
            'agents': {'h': make_agent('h', 'Human', x=10, y=10),
                       'z': make_agent('z', 'Zombie', x=14, y=10)}}


def projection(raw=None, at='0', revision=0):
    return ReadProjection(WorldAggregate.from_record(raw or source()).read_view(),
                          SimpleNamespace(time=Fraction(at), revision=revision, horizon=Fraction(1800)))


class ReadProjectionTests(unittest.TestCase):
    def test_internal_scalar_reads_do_not_serialize_entities(self):
        view = projection()
        with patch('zombie_sim.state_management.world._encode', side_effect=AssertionError('scalar serialized full record')):
            self.assertEqual(view._agent_life('h'), 100)
            self.assertEqual(view._position_at('h'), (10., 10.))

    def test_projection_reuse_never_exposes_mutable_cached_values(self):
        view = projection()
        expected = view.observe('h')
        changed = view.observe('h')
        changed['self_state']['inventory']['FOOD'] = 19
        changed['local_agents']['z']['life'] = 0
        changed['world']['length'] = 1
        self.assertEqual(view.observe('h'), expected)
        view._view_agent('h')['inventory']['FOOD'] = 27
        self.assertEqual(view.observe('h'), expected)
        self.assertEqual(view.state.agent('h').to_record()['inventory']['FOOD'], 0)

    def test_clock_and_world_changes_invalidate_dated_values(self):
        view = projection()
        original = view.observe('h')
        view.update(view.state, SimpleNamespace(time=Fraction(1), revision=0, horizon=Fraction(1800)))
        clock_only = view.observe('h')
        self.assertEqual(clock_only, projection(at='1').observe('h'))
        self.assertNotEqual(clock_only['self_state']['hunger'], original['self_state']['hunger'])
        raw = source();raw['agents']['h']['life'] = 83;raw['agents']['z']['x'] = 70
        raw['barriers'] = {'wall': {'id': 'wall', 'type': 'Obstacle', 'footprint': [11, 0, 12, 100]}}
        raw['revision'] = 1;raw['time'] = '2'
        runtime = SimpleNamespace(time=Fraction(2), revision=1, horizon=Fraction(1800))
        view.update(WorldAggregate.from_record(raw).read_view(), runtime)
        observed = view.observe('h')
        self.assertEqual(observed, projection(raw, '2', 1).observe('h'))
        self.assertEqual(observed['self_state']['life'], 83)
        self.assertNotIn('z', observed['local_agents'])
        self.assertNotEqual(observed['self_state']['hunger'], original['self_state']['hunger'])
        # Previously returned records retain their earlier cursor and values.
        self.assertEqual(original['self_state']['life'], 100)
        self.assertIn('z', original['local_agents'])

    def test_custom_services_keep_per_call_dispatch(self):
        class CustomContinuous(ContinuousEvolution):
            calls = 0
            def _evaluate(self, agent, at):
                self.calls += 1
                result = super()._evaluate(agent, at)
                result['custom_call'] = self.calls
                return result
        view = projection();view.continuous = CustomContinuous(view)
        self.assertEqual(view._view_agent('h')['custom_call'], 1)
        self.assertEqual(view._view_agent('h')['custom_call'], 2)
        class CustomObservation(ObservationBuilder):
            calls = 0
            def _view_agent(self, aid):
                self.calls += 1
                result = super()._view_agent(aid)
                result['custom_view'] = self.calls
                return result
        view = projection();view.observations = CustomObservation(view)
        self.assertEqual(view._view_agent('h')['custom_view'], 1)
        self.assertEqual(view._view_agent('h')['custom_view'], 2)

    def test_preparation_check_can_stop_before_emitting_observation(self):
        class Cancelled(BaseException): pass
        view = projection();calls = []
        def check():
            calls.append(1)
            if len(calls) == 3: raise Cancelled()
        view._preparation_check = check
        with self.assertRaises(Cancelled):view.observe('h')
        self.assertEqual(len(calls), 3)
        del view._preparation_check
        self.assertEqual(view.observe('h'), projection().observe('h'))

    def test_custom_path_evaluation_keeps_per_call_dispatch(self):
        from zombie_sim.engine import Simulation
        class CustomPath(ContinuousEvolution):
            calls = 0
            def _path_position(self, occurrence, time):
                self.calls += 1
                coords, travelled = super()._path_position(occurrence, time)
                return (coords[0] + self.calls*.01, coords[1]), travelled
        with Simulation({'agents':[{'id':'h','type':'Human','x':10,'y':10}],
                         'decision_mode':'scripted','horizon':2},workers=1) as sim:
            sim.submit_intents([{'id':'move','actor':'h','action':'move','parameters':{
                'duration':1,'path':[{'x':10,'y':10,'offset':0},{'x':12,'y':10,'offset':1}]}}])
            sim.advance_until('1/2',return_snapshot=False)
            view = sim._projection
            view.continuous = CustomPath(view)
            self.assertEqual(view._view_agent('h')['x'], 11.01)
            self.assertEqual(view._view_agent('h')['x'], 11.02)
            self.assertEqual(view.continuous.calls, 2)

    def test_custom_projection_dispatch_and_instance_overrides_are_uncached(self):
        class CustomProjection(ReadProjection):
            calls = 0
            def _evaluate(self, agent, at):
                self.calls += 1
                result = super()._evaluate(agent, at)
                result['context_calls'] = self.calls
                return result
        base = projection()
        runtime = SimpleNamespace(time=Fraction(0), revision=0, horizon=Fraction(1800))
        view = CustomProjection(base.state, runtime)
        self.assertEqual(view._view_agent('h')['context_calls'], 1)
        self.assertEqual(view._view_agent('h')['context_calls'], 2)
        base_record = base._agent_record
        calls = []
        def record(aid):
            calls.append(aid)
            result = base_record(aid)
            result['record_calls'] = len(calls)
            return result
        base._agent_record = record
        self.assertEqual(base._view_agent('h')['record_calls'], 1)
        self.assertEqual(base._view_agent('h')['record_calls'], 2)


if __name__ == '__main__':unittest.main()
