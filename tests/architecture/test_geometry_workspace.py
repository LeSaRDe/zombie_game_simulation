"""Exact geometry ownership and repeated-read cost regressions for I29."""
from collections import UserDict
from copy import deepcopy
import math
import unittest
from unittest.mock import patch

from zombie_sim import geometry
from zombie_sim.domain import make_agent
from zombie_sim.state_management import WorldAggregate


class GeometryWorkspaceTests(unittest.TestCase):
    def test_repeated_visibility_work_is_reused_and_cache_is_bounded(self):
        barriers = [{'id': 'wall', 'footprint': [4, 3, 6, 7]}]
        workspace = geometry.RoutingWorkspace(barriers, (10, 10))
        with patch.object(geometry, '_segment_intersects', wraps=geometry._segment_intersects) as intersections:
            expected = workspace.route((1, 5), (9, 5))
            first_calls = intersections.call_count
            self.assertGreater(first_calls, 0)
            self.assertEqual(workspace.route((1, 5), (9, 5)), expected)
            self.assertEqual(intersections.call_count, first_calls)
        bounded = geometry.RoutingWorkspace(barriers, (10, 10), max_cached_segments=3)
        for goal in ((9, 5), (9, 6), (9, 7), (9, 5)):
            self.assertEqual(bounded.route((1, 5), goal), geometry.route((1, 5), goal, barriers, (10, 10)))
            self.assertLessEqual(len(bounded._visibility), 3)

    def test_repeated_obstructed_routes_keep_order_and_owned_geometry(self):
        barriers = [{'id': 'wall', 'footprint': [4, 3, 6, 7]}]
        workspace = geometry.RoutingWorkspace(barriers, (10, 10))
        epsilon = 1e-7
        expected = [(4-epsilon, 3-epsilon), (6+epsilon, 3-epsilon), (9., 5.)]
        self.assertEqual(workspace.route((1, 5), (9, 5)), expected)
        self.assertEqual(workspace.route((1, 5), (9, 5)), expected)
        barriers[0]['footprint'][:] = [0, 0, 10, 10]
        self.assertEqual(workspace.route((1, 5), (9, 5)), expected)
        self.assertEqual(geometry.RoutingWorkspace(barriers, (10, 10)).route((1, 5), (9, 5)), [])

    def test_goals_and_starts_coinciding_with_corners_preserve_ties(self):
        barriers = [UserDict({'id': 'wall', 'footprint': UserDict(xmin=4, ymin=3, xmax=6, ymax=7)})]
        workspace = geometry.RoutingWorkspace(barriers, (10, 10))
        epsilon = 1e-7
        corner = (4-epsilon, 3-epsilon)
        self.assertEqual(workspace.route((1, 5), corner), [corner])
        self.assertEqual(workspace.route(corner, (9, 5)), [(6+epsilon, 3-epsilon), (9., 5.)])
        self.assertEqual(workspace.route((1, 5), (1, 5)), [(1., 5.)])
        # A fresh decision with a newly opened gate must see changed geometry.
        gate = {'id': 'g', 'type': 'Gate', 'mode': 'OPEN', 'footprint': [4, 0, 6, 10]}
        self.assertEqual(geometry.RoutingWorkspace([gate], (10, 10)).route((1, 5), (9, 5)), [(9., 5.)])
        gate['mode'] = 'CLOSED'
        self.assertEqual(geometry.RoutingWorkspace([gate], (10, 10)).route((1, 5), (9, 5)), [])

    def test_closed_collision_contacts_and_mapping_adapters(self):
        rectangle = UserDict(footprint=UserDict(xmin=4, ymin=3, xmax=6, ymax=7))
        for a, b, expected in [((1, 3), (4, 3), True), ((1, 3), (9, 3), True),
                               ((4, 5), (4, 5), True), ((1, 2), (9, 2), False),
                               ((1, 2), (4, 3), True), ((1, 3), (3, 3), False)]:
            with self.subTest(a=a, b=b):
                self.assertEqual(geometry.segment_intersects(UserDict(x=a[0], y=a[1]), b, rectangle), expected)
        self.assertEqual(math.copysign(1, geometry.point({'x': -0.0, 'y': 0})[0]), -1)

    def test_visibility_cache_does_not_normalize_signed_zero_path_values(self):
        from zombie_sim.policies import _route
        barriers = [{'id': 'wall', 'footprint': [4, 3, 6, 7]}]
        workspace = geometry.RoutingWorkspace(barriers, (10, 10))
        for zero in (-0.0, 0.0, -0.0):
            # Equal float keys may reuse collision booleans; waypoint values
            # must still come from this request, including the signed zero.
            blocked = workspace.route((9, 5), (zero, 5))
            self.assertGreater(len(blocked), 1)
            self.assertEqual(math.copysign(1, blocked[-1][0]), math.copysign(1, zero))
            direct = workspace.route((1, 0), (zero, -0.0))
            self.assertEqual(math.copysign(1, direct[-1][0]), math.copysign(1, zero))
            self.assertEqual(math.copysign(1, direct[-1][1]), -1)
        with geometry.RoutingScope():
            for zero in (-0.0, 0.0):
                result = _route((zero, 5), (9, 5), barriers, (10, 10))
                self.assertEqual(math.copysign(1, result[0][0]), math.copysign(1, zero))

    def test_model_scope_reuses_only_matching_geometry_and_is_bounded(self):
        wall = {'id': 'wall', 'footprint': [4,3,6,7]}
        with geometry.RoutingScope(max_workspaces=2) as scope:
            with patch.object(geometry, '_segment_intersects', wraps=geometry._segment_intersects) as calls:
                expected = geometry.route((1,5),(9,5),[wall],(10,10))
                first = calls.call_count
                self.assertEqual(geometry.route((1,5),(9,5),[deepcopy(wall)],(10,10)),expected)
                self.assertEqual(calls.call_count,first)
            for barriers,bounds in [([dict(wall, type='Gate',mode='OPEN')],(10,10)),
                                    ([dict(wall,footprint=[4,0,6,10])],(10,10)),
                                    ([wall],(20,20))]:
                self.assertEqual(geometry.route((1,5),(9,5),barriers,bounds),
                                 geometry.RoutingWorkspace(barriers,bounds).route((1,5),(9,5)))
                self.assertLessEqual(len(scope._workspaces),2)
        self.assertFalse(scope._active)
        self.assertFalse(scope._workspaces)
        self.assertIsNone(geometry._routing_scope.get())

    def test_nested_model_scopes_and_failures_do_not_leak(self):
        from zombie_sim.engine import _policy_call
        wall = {'id':'wall','footprint':[4,3,6,7]}
        captured=[]
        def model(*args):
            captured.append(geometry._routing_scope.get())
            geometry.route((1,5),(9,5),[wall],(10,10))
            raise RuntimeError('custom plugin failed')
        with geometry.RoutingScope() as outer:
            geometry.route((1,5),(9,5),[wall],(10,10))
            with patch('zombie_sim.policies.choose', model):
                result=_policy_call(({'self_state':{'id':'h'}},{},1,'plugin',{}))
            self.assertEqual(result[2]['fallback_reason'],'MODEL_EXCEPTION')
            self.assertIs(geometry._routing_scope.get(),outer)
            self.assertIsNot(captured[0],outer)
            self.assertFalse(captured[0]._active)
            self.assertFalse(captured[0]._workspaces)
            self.assertTrue(outer._workspaces)
        class Cancelled(BaseException):pass
        with self.assertRaises(Cancelled):
            with geometry.RoutingScope() as cancelled:
                geometry.route((1,5),(9,5),[wall],(10,10))
                raise Cancelled()
        self.assertFalse(cancelled._workspaces)
        self.assertIsNone(geometry._routing_scope.get())

    def test_membership_and_keys_never_encode_records(self):
        world = WorldAggregate.from_record({'run_id': 'membership', 'agents': {'7': make_agent('7', 'Human')}})
        records = world.read_view()['agents']
        with patch('zombie_sim.state_management.world._encode', side_effect=AssertionError('membership encoded an entity')):
            self.assertIn('7', records)
            self.assertIn(7, records)
            self.assertNotIn('missing', records)
            self.assertIn('7', records.keys())
            self.assertIn(7, records.keys())
        original = deepcopy(records['7'])
        first = records[7]
        first['inventory']['FOOD'] = 19
        self.assertEqual(records['7'], original)


if __name__ == '__main__':
    unittest.main()
