"""I29: compact scenes equal full-history projection without copying hidden history."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import random
import unittest
from unittest.mock import patch

from zombie_sim.storage import History, _pack, _unpack, canonical
from zombie_sim.persistence.memory import InMemoryHistory
from zombie_sim.visualization import VisualizationService


def state():
    return {'time':'0','revision':0,'agents':{'h':{'id':'h','type':'Human','life':100,
        'stamina':50,'hunger':20,'x':2,'y':2,'active_action':'old'}},
        'occurrences':{'old':{'action':'wait','start_at':'0','planned_end':'10'},
                       'unused':{'payload':list(range(5000))}},
        'intents':{'hidden':{'payload':list(range(5000))}},
        'episodes':{},'reservations':{'retained':{'amount':3}},'world':{'length':100,'width':100}}


def scene_oracle(value):
    result=deepcopy(value)
    active={a.get('active_action') for a in value.get('agents',{}).values() if a.get('active_action')}
    if 'occurrences' in result:result['occurrences']={k:v for k,v in result['occurrences'].items() if k in active}
    result.pop('intents',None)
    return result


class SceneQueryTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)

    def histories(self):
        for kind in ('sqlite','contract-memory'):
            h=History(Path(self.temp.name)/f'{kind}.sqlite',state(),anchor_interval=3) if kind=='sqlite' else InMemoryHistory(state())
            self.addCleanup(h.close)
            yield h

    def populate(self,h):
        h.append('1/3',delta=[['set',['time'],'1/3'],['set',['revision'],1],
            ['set',['occurrences','next'],{'action':'rest','start_at':'1/3','planned_end':'10'}],
            ['set',['agents','h','active_action'],'next'],['set',['intents','new'],{'action':'rest'}]])
        h.append('1/3',delta=[['set',['revision'],2],['set',['occurrences','next','extra'],{'value':2}],
            ['remove',['occurrences','old']]])
        h.append('1',delta=[['set',['time'],'1'],['set',['revision'],3],['set',['agents','h','life'],0],
            ['set',['agents','h','active_action'],None]])

    def test_I29_exact_cursor_scene_and_full_history_preserved(self):
        for h in self.histories():
            with self.subTest(backend=type(h).__name__):
                self.populate(h)
                before=h.state_at()
                for at,rev in [(None,0),('1/3',1),('1/3',2),('1/2',3),(None,3)]:
                    expected=scene_oracle(h.state_at(at,rev))
                    actual=h.scene_at(at,rev)
                    self.assertEqual(actual,expected)
                    actual['agents']['h']['life']=-10
                    self.assertEqual(h.scene_at(at,rev),expected)
                self.assertEqual(h.state_at(),before)
                self.assertIn('unused',before['occurrences'])
                self.assertIn('hidden',before['intents'])

    def test_I29_whole_collection_and_root_replacements(self):
        for h in self.histories():
            h.append('0',delta=[['set',['occurrences'],{'next':{'action':'wait','start_at':'0','planned_end':'10'}}],
                              ['set',['agents','h','active_action'],'next']])
            self.assertEqual(h.scene_at(),scene_oracle(h.state_at()))
            replacement=state();replacement['revision']=2
            h.append('0',delta=[['set',[],replacement]])
            self.assertEqual(h.scene_at(),scene_oracle(h.state_at()))
            h.append('0',delta=[['remove',['occurrences']],['set',['agents','h','active_action'],None]])
            self.assertEqual(h.scene_at(),scene_oracle(h.state_at()))

    def test_I29_scene_projector_matches_full_oracle_and_does_not_mutate_history(self):
        viz=VisualizationService()
        for h in self.histories():
            self.populate(h);before=h.state_at()
            for at,rev in [('0',0),('1/3',1),('1/2',2),('1',3)]:
                expected=viz.view_bundle(viz.project_state(h.state_at(at,rev),at))
                actual=viz.view_bundle(viz.scene_state(h,at,rev))
                self.assertEqual(actual,expected)
            self.assertEqual(h.state_at(),before)

    def test_I29_custom_projectors_and_legacy_adapters_receive_complete_state(self):
        h=InMemoryHistory(state());self.addCleanup(h.close)
        class Legacy:
            def state_at(self,*args,**kwargs):return h.state_at(*args,**kwargs)
        def custom(value,at):
            self.assertIn('intents',value);return value
        self.assertEqual(VisualizationService(projector=custom).scene_state(h),h.state_at())
        viz=VisualizationService()
        self.assertEqual(viz.view_bundle(viz.scene_state(Legacy())),viz.view_bundle(viz.project_state(h.state_at())))

    def test_I29_inactive_history_is_not_deepcopied(self):
        h=History(Path(self.temp.name)/'copy.sqlite',state());self.addCleanup(h.close)
        original=deepcopy
        def guarded(value,*args,**kwargs):
            if isinstance(value,dict) and ('hidden' in value.get('intents',{}) or 'unused' in value.get('occurrences',{})):
                self.fail('Scene copied full hidden action history')
            return original(value,*args,**kwargs)
        with patch('copy.deepcopy',guarded),patch('zombie_sim.runtime.deepcopy',guarded):
            VisualizationService().scene_state(h)

    def test_I29_custom_bundle_and_measurements_keep_complete_inputs(self):
        h=InMemoryHistory(state());self.addCleanup(h.close)
        class CustomBundle(VisualizationService):
            def view_bundle(self,value,**kwargs):
                result=super().view_bundle(value,**kwargs)
                result['intent_count']=len(value['intents'])
                return result
        class CustomMetrics(VisualizationService):
            def resources(self,value):return {'intents':len(value['intents'])}
        for viz in (CustomBundle(),CustomMetrics()):
            expected=viz.view_bundle(viz.project_state(h.state_at()))
            self.assertEqual(viz.view_bundle(viz.scene_state(h)),expected)

    def test_I29_instance_projector_override_keeps_complete_inputs(self):
        h=InMemoryHistory(state());self.addCleanup(h.close)
        viz=VisualizationService();seen=[]
        def custom(value,at):
            seen.append(len(value['intents']));return value
        viz.project_state=custom
        self.assertEqual(viz.scene_state(h),h.state_at())
        self.assertEqual(seen,[1])

    def test_I29_cancellation_and_corruption_are_not_hidden_by_filtering(self):
        h=History(Path(self.temp.name)/'integrity.sqlite',state(),anchor_interval=100);self.addCleanup(h.close)
        self.populate(h)
        def cancelled():raise RuntimeError('cancelled')
        with self.assertRaisesRegex(RuntimeError,'cancelled'):h.scene_at(check_cancelled=cancelled)
        h.connection.execute('UPDATE commits SET patch=? WHERE revision=1',(_pack([['set',['intents'],{}]]),));h.connection.commit()
        with self.assertRaisesRegex(ValueError,'checksum'):h.scene_at()

    def test_I29_legacy_anchor_validation_and_tampering(self):
        h=History(Path(self.temp.name)/'legacy.sqlite',state());self.addCleanup(h.close)
        initial=h.state_at(revision=0)
        h.connection.execute('UPDATE commits SET anchor=? WHERE revision=0',(_pack(initial),));h.connection.commit()
        self.assertEqual(h.scene_at(),scene_oracle(initial))
        initial['intents']['hidden']['payload']=[0]
        h.connection.execute('UPDATE commits SET anchor=? WHERE revision=0',(_pack(initial),));h.connection.commit()
        with self.assertRaisesRegex(ValueError,'Legacy anchor'):h.scene_at()

    def test_I29_modern_anchor_checksum_still_covers_omitted_intents(self):
        h=History(Path(self.temp.name)/'anchor.sqlite',state());self.addCleanup(h.close)
        raw=h.connection.execute('SELECT anchor FROM commits WHERE revision=0').fetchone()[0]
        envelope=_unpack(raw);envelope['state']['intents']['hidden']['payload']=[0]
        h.connection.execute('UPDATE commits SET anchor=? WHERE revision=0',(_pack(envelope),));h.connection.commit()
        with self.assertRaisesRegex(ValueError,'anchor checksum'):h.scene_at()

    def test_I29_generated_action_switches_and_patch_shapes_match_full_queries(self):
        h=History(Path(self.temp.name)/'generated.sqlite',state(),anchor_interval=13);self.addCleanup(h.close)
        rng=random.Random(29031)
        for revision in range(1,81):
            key=str(rng.randrange(8));active=rng.choice([None,key,'old'])
            changes=[['set',['time'],str(revision)],['set',['revision'],revision],
                     ['set',['agents','h','active_action'],active]]
            choice=revision%5
            if choice==0:changes += [['set',['occurrences'],{key:{'value':revision}}]]
            elif choice==1:changes += [['set',['occurrences',key],{'value':revision}]]
            elif choice==2:changes += [['set',['occurrences',key,'nested'],{'number':revision}]]
            elif choice==3:changes += [['remove',['occurrences',key]]]
            else:changes += [['remove',['occurrences']]]
            h.append(str(revision),delta=changes)
            self.assertEqual(h.scene_at(),scene_oracle(h.state_at()),revision)
            if revision%9==0:
                selected=rng.randrange(revision)
                self.assertEqual(h.scene_at(revision=selected),scene_oracle(h.state_at(revision=selected)))

    def test_I29_real_simulation_movement_conversion_and_projection_ownership(self):
        from zombie_sim.engine import Simulation
        viz=VisualizationService()
        with Simulation({'agents':[{'id':'h','type':'Human','x':10,'y':10,'infected':True},
                                   {'id':'m','type':'Human','x':20,'y':20}],
                         'decision_mode':'scripted','incubation_duration':2,'horizon':4},workers=1,
                        history_path=Path(self.temp.name)/'actual.sqlite') as sim:
            sim.submit_intents([{'id':'rest','actor':'h','action':'rest','parameters':{'duration':4}},
                                {'id':'move','actor':'m','action':'move','parameters':{
                                    'duration':1,'path':[{'x':20,'y':20,'offset':0},{'x':22,'y':20,'offset':1}]}}])
            sim.advance_until(3,return_snapshot=False)
            before=sim.snapshot();count=len(sim.history.events())
            for at in ('0','1/2','1','3/2','2','5/2','3'):
                full=sim.history.state_at(at);unchanged=deepcopy(full)
                expected=viz.view_bundle(viz.project_state(full,at))
                actual=viz.view_bundle(viz.scene_state(sim.history,at))
                self.assertEqual(actual,expected,at)
                self.assertEqual(full,unchanged)
            self.assertEqual(sim.snapshot(),before)
            self.assertEqual(len(sim.history.events()),count)
            self.assertEqual(before['agents']['h']['type'],'Zombie')


if __name__=='__main__':unittest.main()
