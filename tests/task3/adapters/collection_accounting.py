"""Real complete-world collection and stale-shard qualification bindings."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import random
import sqlite3


def _scenario(count):
    return {"preset":"small","horizon":.1,"world":{"length":100,"width":100},
            "agents":[{"id":f"human-{index}","type":"Human","x":10+4*index,"y":10} for index in range(count)],
            "barriers":[],"stockpiles":[],"shelters":[]}


def _settings(**overrides):
    from zombie_sim.marl.config import MARLConfig
    return MARLConfig.from_dict({"decisions":4,"rollout":4,"epochs":1,"sequence_length":2,"burn_in":0,
                                "minibatch":8,"buffer_limit":64,"min_free_bytes":0,"species":"Human",**overrides})


def _decisions(episodes):
    rows=[]
    for episode in episodes:
        with episode.open() as store:
            for row in store.connection.execute("SELECT id,controller,time,end FROM decisions ORDER BY id"):
                identity=json.loads(row["controller"])
                rows.append({"world_id":identity["run_id"],"controller_id":identity["agent_id"],"generation":identity["generation"],
                             "ordinal":row["id"],"start":row["time"],"end":row["end"]})
    return rows


def _disk_count(root):
    count=0
    for path in Path(root).glob("episodes/*/rollout.sqlite"):
        with sqlite3.connect(f"file:{path}?mode=ro",uri=True) as connection:
            if connection.execute("SELECT 1 FROM sqlite_master WHERE name='decisions'").fetchone():
                count+=connection.execute("SELECT COUNT(*) FROM decisions").fetchone()[0]
    return count


def execute(request,context):
    import torch
    from zombie_sim.marl.trainer import Trainer
    from zombie_sim.marl.collector import collect_episode
    from zombie_sim.marl.optimization import recurrent_ppo_update
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    operation=request["operation"]
    inputs=request["inputs"]
    output=Path(context["output_dir"])/"production"
    if operation == "collector.drain":
        names=list(inputs["world_decisions"])
        # Each fixture world has a .1-second finite horizon, shorter than every
        # legal generated action. Its prescribed number of agents therefore
        # creates one real initial decision apiece, with admitted work pending.
        scenarios={name:_scenario(inputs["world_decisions"][name]) for name in names}
        settings=_settings(decisions=inputs["target"],rollout=inputs["target"],env_workers=len(names),max_episodes=len(names))
        trainer=Trainer(scenarios[names[0]],output,settings)
        original_arguments=trainer._episode_arguments
        launches=[]
        def arguments(species,index):
            value=original_arguments(species,index)
            value["scenario"]=deepcopy(scenarios[names[index]])
            value["metadata"]["fixture_world"]=names[index]
            launches.append({"world":names[index],"committed_decisions":_disk_count(output)})
            return value
        trainer._episode_arguments=arguments
        steps=[]
        originals={}
        for name,optimizer in trainer.optimizers.items():
            originals[name]=optimizer.step
            def step(*args,_name=name,**kwargs):
                steps.append({"optimizer":_name,"after_decision":_disk_count(output)})
                return originals[_name](*args,**kwargs)
            optimizer.step=step
        episodes,count=trainer._collect("Human",inputs["target"])
        early_steps=deepcopy(steps)
        rows=_decisions(episodes)
        diagnostics=recurrent_ppo_update(trainer.actors,trainer.critics,trainer.optimizers,episodes,settings,"Human",
                                          trainer.minibatch_rng,policy_version="update-0")
        return {"result":{"collected_decisions":len(rows),"overshoot":len(rows)-inputs["target"],
                 "new_worlds_after_target":[item["world"] for item in launches if item["committed_decisions"]>=inputs["target"]],
                 "update_after_decision":min((item["after_decision"] for item in steps),default=None),
                 "early_weight_updates":early_steps,"decision_rows":rows,"actual_world_metrics":[e.metrics for e in episodes],
                 "optimizer_diagnostics":diagnostics},
                "trace":[{"kind":"world_launched",**entry} for entry in launches]+[
                  {"kind":"collection_complete","generation":0,"decisions":count}]+[
                  {"kind":"optimizer_step","generation":0,**step} for step in steps]}
    if operation == "collector.stale_shard":
        settings=_settings()
        trainer=Trainer(_scenario(1),output,settings)
        episode=collect_episode(_scenario(1),{"Human":trainer.actors["Human"]},{"Human":trainer.critics["Human"]},
                                output/"episode",settings=settings,seed=7,training_species="Human",policy_version=inputs["shard_version"])
        optimized=[]
        originals={}
        for name,optimizer in trainer.optimizers.items():
            originals[name]=optimizer.step
            def step(*args,_name=name,**kwargs):
                optimized.append(_name)
                return originals[_name](*args,**kwargs)
            optimizer.step=step
        category=None
        try:
            recurrent_ppo_update(trainer.actors,trainer.critics,trainer.optimizers,[episode],settings,"Human",random.Random(0),
                                 policy_version=inputs["active_version"])
        except ValueError as error:
            category=str(error).split(":",1)[0]
        return {"result":{"error_category":category,"optimized_rows":len(_decisions([episode])) if optimized else 0},
                "trace":[{"kind":"optimizer_step","optimizer":name} for name in optimized]}
    raise NotImplementedError(operation)


class Adapter:
    def execute(self,request,context):
        return execute(request,context)


def create_adapter():
    return Adapter()
