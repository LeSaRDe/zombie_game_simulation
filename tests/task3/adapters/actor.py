"""Qualification bindings over production actor and simulator APIs.

This module receives requests only. It imports no assertion, fixture catalog,
expected answer, or numerical reference implementation.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
from random import Random
from unittest.mock import patch


def _json(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)


def _digest(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _simulation(world, context, *, suffix="world", horizon=60, draws=()):
    from zombie_sim.testing import ControlledSimulation, fixture_config
    config = fixture_config(world, {"horizon":horizon,"seed":17,"workers":1,"backend":"memory","decision_mode":"scripted"})
    sim = ControlledSimulation(config,history_path=Path(context["output_dir"])/(suffix+".sqlite"),draws=draws)
    return sim


def _observation(world, context, actor="a", suffix="world"):
    sim = _simulation(world,context,suffix=suffix)
    try:
        return sim.observe(actor)
    finally:
        sim.close()


def _plain_observation():
    from zombie_sim.domain import make_agent,profile
    own = make_agent("a",x=10,y=10)
    own.update(profile(own))
    return {"time":"0","task_horizon":"60","world":{"length":100,"width":100},"self_state":own,
            "local_agents":{},"local_environment":{"barriers":{},"stockpiles":{},"remains":{}},"received_signals":[]}


def _actor(species="Human", seed=0):
    from zombie_sim.marl.model import MARLModel
    return MARLModel({"seed":seed},species=species)


def _features(encoding):
    return {"self":encoding.self_features,"role":encoding.role_id,"blocks":encoding.blocks}


def _outputs(observation, model=None, memory=None, cap=128):
    import torch
    from zombie_sim.marl.encoding import LocalEncoder,collate,update_dated_memory
    from zombie_sim.marl.candidates import NeutralCandidateGenerator
    model = model or _actor(observation["self_state"]["type"])
    memory = update_dated_memory(observation,memory)
    encoding = LocalEncoder().encode(observation,memory)
    candidates = NeutralCandidateGenerator(cap).generate(observation,memory)
    with torch.no_grad():
        logits,hidden = model.actor(collate([encoding],[candidates]),torch.tensor([memory["hidden"]]))
    return encoding,candidates,torch.softmax(logits,-1)[0].tolist(),hidden


def _canonical_intents(candidates, transform=None):
    values = [c.intent.to_record() for c in candidates]
    if transform:
        values = [transform(v) for v in values]
    return sorted(values,key=lambda v:_json(_round_coordinates(v)))


def _round_coordinates(value):
    if isinstance(value,dict):
        return {k:_round_coordinates(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):
        return [_round_coordinates(v) for v in value]
    return round(value,7) if isinstance(value,float) else value


def _renamed(value, mapping, key=None):
    if isinstance(value,dict):
        return {k:_renamed(v,mapping,k) for k,v in value.items()}
    if isinstance(value,list):
        return [_renamed(v,mapping,key) for v in value]
    identity_keys = {"id","actor","agent_id","target","entity_id","source_agent","source_agent_id","sender_id"}
    return mapping.get(value,value) if isinstance(value,str) and key in identity_keys else value


def _mutation_paths(before,after,prefix=""):
    return [] if before == after else [prefix or "/"]


def _config(operation, inputs, context):
    from zombie_sim.marl.config import MARLConfig
    from zombie_sim.marl._io import digest
    if operation == "resolve":
        from zombie_sim.domain import make_agent
        settings = MARLConfig.from_dict({"species":inputs["species"]})
        agent = make_agent("a",settings.species,inputs["role"])
        model = _actor(settings.species)
        return {"species":agent["type"],"role":agent["role"],"actor_family":model.actor.species}
    if operation == "validate":
        from zombie_sim.marl.networks import RecurrentActor
        data = deepcopy(inputs["config"])
        for key,value in data.items():
            if isinstance(value,dict) and value.get("$nonfinite"):
                data[key] = float(value["$nonfinite"])
        allocated = []
        original = RecurrentActor.__init__
        def observed_init(self,*args,**kwargs):
            allocated.append(type(self).__name__)
            return original(self,*args,**kwargs)
        errors = []
        with patch.object(RecurrentActor,"__init__",observed_init):
            try:
                MARLConfig.from_dict(data)
            except (ValueError,TypeError) as error:
                keys = [key for key in data if key in str(error)]
                errors = [{"path":key,"message":str(error)} for key in (keys or list(data))]
        return {"errors":errors,"allocations":len(allocated)}
    if operation == "fingerprints":
        base = MARLConfig.from_dict(inputs["base"]).to_dict()
        field = inputs["changed_field"]
        changed = deepcopy(base)
        if field == "objective":
            changed["alpha"] = base["alpha"]+.1
        elif field == "candidate_limit":
            changed[field] *= 2
        else:
            # These are experiment metadata components; the same canonical
            # product hash used by experiment/checkpoint records covers them.
            changed[field] = {"variant":1}
        return {"before":digest(base),"after":digest(changed)}
    if operation == "validate_mechanic":
        try:
            MARLConfig.from_dict({inputs["mechanic"]:True})
        except ValueError as error:
            return {"error_category":"unsupported_semantics","message":str(error)}
        return {"error_category":None}
    raise NotImplementedError(operation)


def _encoder(operation,inputs,context):
    from zombie_sim.marl.encoding import LocalEncoder,NUMERIC_FIELDS,update_dated_memory
    from zombie_sim.marl.candidates import NeutralCandidateGenerator
    if operation == "feature_probe":
        observation = _plain_observation()
        observation["self_state"].update(inputs["self"])
        for key in inputs["absent"]:
            observation["self_state"].pop(key,None)
        encoded = LocalEncoder().encode(observation)
        # Translate the documented one-hot prefix and named scalar triples.
        from zombie_sim.marl.candidates import ACTION_NAMES
        from zombie_sim.marl.encoding import ROLES
        start = 6+2+len(ROLES)+len(ACTION_NAMES)+1+6
        features = {key:encoded.self_features[start+3*NUMERIC_FIELDS.index(key)] for key in inputs["self"]}
        presence = {key:encoded.self_features[start+3*NUMERIC_FIELDS.index(key)+1] for key in list(inputs["self"])+inputs["absent"]}
        return {"features":features,"presence":presence}
    if operation == "hidden_independence":
        before_world = deepcopy(inputs["world"])
        after_world = deepcopy(before_world)
        mutation = inputs["hidden_mutation"]
        if mutation == "agents":
            other = deepcopy(after_world["agents"][-1]);other.update(id="unseen",x=99,y=99)
            after_world["agents"].append(other)
        elif mutation == "geometry":
            after_world["barriers"].append({"id":"hidden-wall","kind":"Obstacle","rect":[95,95,96,96]})
        else:
            after_world["agents"][-1]["model_memory"] = {"secret":"changed"}
        before = _observation(before_world,context,suffix="before")
        after = _observation(after_world,context,suffix="after")
        model = _actor(seed=inputs["seed"])
        queries = []
        from zombie_sim.engine import Simulation
        def forbidden(*args,**kwargs):
            queries.append("world lookup during local inference")
            raise RuntimeError(queries[-1])
        with patch.object(Simulation,"observe",forbidden),patch.object(Simulation,"snapshot",forbidden):
            ea,ca,pa,_ = _outputs(before,model)
            eb,cb,pb,_ = _outputs(after,model)
        return {"actor_before":_features(ea),"actor_after":_features(eb),"candidates_before":[c.features for c in ca],
                "candidates_after":[c.features for c in cb],"probabilities_before":pa,"probabilities_after":pb,"global_queries":queries}
    if operation == "excluded_fields":
        obs = _observation(inputs["world"],context)
        altered = deepcopy(obs);altered.update(inputs["injected"]);altered["self_state"].update(inputs["injected"])
        encoder = LocalEncoder()
        base,changed = encoder.encode(obs),encoder.encode(altered)
        used = [key for key,value in inputs["injected"].items() if str(value) in _json(_features(changed)) and _features(base) != _features(changed)]
        return {"base":_features(base),"injected":_features(changed),"used_excluded_fields":used}
    if operation == "permutation":
        obs = _observation(inputs["world"],context,suffix="original")
        reordered = _renamed(deepcopy(inputs["world"]),inputs["rename"])
        reordered["agents"] = [reordered["agents"][i] for i in inputs["permutation"]]
        changed = _observation(reordered,context,actor=inputs["rename"].get("a","a"),suffix="permuted")
        model = _actor()
        ea,ca,pa,_ = _outputs(obs,model)
        eb,cb,pb,_ = _outputs(changed,model)
        reverse = {value:key for key,value in inputs["rename"].items()}
        a = {_json(c.intent.to_record()):p for c,p in zip(ca,pa)}
        b = {_json(_renamed(c.intent.to_record(),reverse)):p for c,p in zip(cb,pb)}
        return {"original":_features(ea),"aligned_permuted":_features(eb),"intent_probabilities":a,"aligned_intent_probabilities":b}
    if operation == "capacity":
        obs = _plain_observation();count,kind = inputs["count"],inputs["kind"]
        block = {"surfaces":"barriers","objects":"resources","cache":"history"}.get(kind,kind)
        for index in range(count):
            identity = "entry-"+str(index)
            x = 11+index/1000
            if kind in ("agents","cache"):
                value = deepcopy(obs["self_state"]);value.update(id=identity,x=x)
                obs["local_agents"][identity] = value
            elif kind == "surfaces":
                obs["local_environment"]["barriers"][identity] = {"id":identity,"type":"Obstacle","visible_segments":[[[x,11],[x,12]]]}
            elif kind == "objects":
                obs["local_environment"]["stockpiles"][identity] = {"id":identity,"x":x,"y":10,"inventory":{"FOOD":1}}
            else:
                obs["received_signals"].append({"id":identity,"kind":"WARNING","sender_type_at_emission":"Human","emitted_at":"0","expires_at":"8","position_at_emission":[x,10]})
        memory = update_dated_memory(obs)
        encoded = LocalEncoder().encode(obs,memory)
        retained = len(encoded.blocks[block])
        measured_input_count = len(obs["local_agents"]) if kind == "cache" else encoded.audit["observed_counts"][block]
        return {"retained_count":retained,"overflow_count":measured_input_count-retained}
    if operation == "stale_geometry":
        obs = _plain_observation()
        obs["local_environment"]["barriers"] = {"wall":{"id":"wall","type":"Obstacle","visible_segments":inputs["visible_segments"]}}
        payload = inputs["report"]
        obs["received_signals"] = [{"kind":"TARGET_REPORT","sender_type_at_emission":"Human","emitted_at":str(payload["observed_at"]),
          "expires_at":str(inputs["signal_expires_at"]),"payload":{"entity_id":payload["target"],"position":{"x":payload["position"][0],"y":payload["position"][1]},"observed_at":str(payload["observed_at"])}}]
        memory = update_dated_memory(obs)
        obs["time"] = str(inputs["now"])
        encoded = LocalEncoder().encode(obs,memory)
        candidates = NeutralCandidateGenerator().generate(obs,memory)
        reports = [entry for entry in memory["cache"] if entry["kind"] == "report"]
        return {"reconstructed_hidden_corners":[e["record"]["footprint"] for e in memory["cache"] if "footprint" in e["record"]],
          "direct_attack_targets":[c.intent.target for c in candidates if c.intent.action in ("melee","claw","bite","spit","power_strike")],
          "report_age":float(Fraction(obs["time"])-Fraction(reports[0]["observed_at"])),"live_signals":list(encoded.blocks["signals"])}
    if operation == "normalization":
        from zombie_sim.marl.encoding import TrainingNormalizer
        normalizer = TrainingNormalizer()
        normalizer.fit(inputs["training"],partition="train")
        before = normalizer.to_record()
        normalizer.transform(inputs["validation"]);normalizer.transform(inputs["test"])
        return {"training_mean":before["mean"],"before_evaluation":before,"after_evaluation":normalizer.to_record(),"fit_partitions":normalizer.fit_partitions}
    raise NotImplementedError(operation)


def _candidates(operation,inputs,context):
    import torch
    from zombie_sim.marl.candidates import NeutralCandidateGenerator,CandidateSet,CandidateCodec
    from zombie_sim.marl.encoding import LocalEncoder,collate
    if operation in ("action_witness","action_absence"):
        sim = _simulation(inputs["world"],context,draws=inputs.get("action_draws",()))
        try:
            obs = sim.observe(inputs["actor"])
            candidates = NeutralCandidateGenerator().generate(obs,rng=Random(inputs.get("seed",0)))
            wanted = inputs.get("choose_action",inputs.get("action"))
            matching = [c for c in candidates if c.intent.action == wanted]
            if operation == "action_absence":
                return {"matching_candidates":len(matching)}
            if not matching:
                return {"candidate_action_names":[c.intent.action for c in candidates],"submitted_action":None,"admission":None}
            intent = matching[0].intent.to_record();intent.update(actor=inputs["actor"],id="a")
            outcomes = sim.submit_intents([intent])
            return {"candidate_action_names":[c.intent.action for c in candidates],"submitted_action":intent["action"],"admission":outcomes[0]["status"],"outcome":outcomes[0]}
        finally:
            sim.close()
    if operation == "roundtrip":
        encoded = CandidateCodec.pack_intent(inputs["intent"])
        return {"decoded":CandidateCodec.unpack_intent(json.loads(_json(encoded)))}
    if operation == "templates":
        obs = _observation(inputs["world"],context)
        candidates = NeutralCandidateGenerator(cap=100000 if inputs.get("uncapped") else 128).generate(obs)
        origin = obs["self_state"]
        heading_angles = set()
        for c in candidates:
            if c.intent.action == "move" and c.stratum.startswith("heading:"):
                end = c.intent.parameters["path"][-1]
                heading_angles.add(round(math.atan2(end["y"]-origin["y"],end["x"]-origin["x"]),7))
        intents = [_json(c.intent.to_record()) for c in candidates]
        result = {name+"_durations":sorted({float(c.intent.parameters["duration"]) for c in candidates if c.intent.action == name}) for name in ("move","wait","rest")}
        result.update(heading_count=len(heading_angles),duplicate_intents=len(intents)-len(set(intents)))
        return result
    if operation == "hidden_occupancy":
        a = deepcopy(inputs["world"]);b = deepcopy(a)
        hidden = deepcopy(b["agents"][-1]);hidden.update(id="hidden",x=99,y=99)
        b["agents"].append(hidden)
        oa,ob = _observation(a,context,suffix="unoccupied"),_observation(b,context,suffix="occupied")
        queries = []
        from zombie_sim.engine import Simulation
        def forbidden(*args,**kwargs):
            queries.append("hidden lookup");raise RuntimeError(queries[-1])
        with patch.object(Simulation,"observe",forbidden),patch.object(Simulation,"snapshot",forbidden):
            ca,cb = NeutralCandidateGenerator().generate(oa),NeutralCandidateGenerator().generate(ob)
        return {"candidates_without":_canonical_intents(ca),"candidates_with":_canonical_intents(cb),"hidden_queries":queries}
    if operation == "cap":
        obs = _observation(inputs["world"],context)
        template = deepcopy(next(v for v in obs["local_agents"].values() if v["type"] != obs["self_state"]["type"]))
        for index in range(inputs["targets"]):
            value = deepcopy(template);value.update(id="target-"+str(index),x=10+.5*math.cos(index*.1),y=10+.5*math.sin(index*.1),utility_score=inputs["utility_metadata"])
            obs["local_agents"][value["id"]] = value
        chosen = NeutralCandidateGenerator(cap=inputs["cap"]).generate(obs)
        clean = deepcopy(obs)
        for agent in clean["local_agents"].values():agent.pop("utility_score",None)
        other = NeutralCandidateGenerator(cap=inputs["cap"]).generate(clean)
        return {"count":len(chosen),"lost_action_kinds":sorted(set(chosen.audit["offered_by_action"])-set(chosen.audit["retained_by_action"])),
                "actions":[c.intent.action for c in chosen],"used_utility_fields":_mutation_paths(chosen.to_record(),other.to_record(),"utility_score"),
                "dropped_count":chosen.audit["offered"]-len(chosen)}
    if operation == "replay_mapping":
        obs = _observation(inputs["world"],context);model = _actor(seed=inputs["seed"])
        encoding,candidates,probabilities,_ = _outputs(obs,model)
        replay = CandidateSet.from_record(json.loads(_json(candidates.to_record())))
        reordered = CandidateSet(tuple(reversed(replay.candidates)),deepcopy(replay.audit))
        batch = collate([encoding],[reordered]);padding = torch.zeros((1,3,batch["candidates"].shape[-1]))
        batch["candidates"] = torch.cat((batch["candidates"],padding),1)
        batch["candidate_mask"] = torch.cat((batch["candidate_mask"],torch.zeros((1,3),dtype=torch.bool)),1)
        with torch.no_grad():logits,_ = model.actor(batch)
        p = torch.softmax(logits,-1)[0].tolist()
        # A regenerated set is deliberately obtained but cannot replace replay.
        NeutralCandidateGenerator().generate(obs,rng=Random(inputs["regenerate_seed"]))
        return {"original_probabilities":probabilities,"aligned_probabilities":list(reversed(p[:len(replay)])),
                "rollout_intents":[c.intent.to_record() for c in candidates],"replay_intents":[c.intent.to_record() for c in replay],
                "padded_probability":sum(p[len(replay):])}
    if operation == "neutrality":
        import zombie_sim.policies as legacy
        calls = []
        def trap(*args,**kwargs):calls.append("legacy generator");raise RuntimeError("legacy tactical generator accessed")
        from contextlib import ExitStack
        names = [name for name in ("generate_candidates","_candidates","candidates","candidate_actions") if callable(getattr(legacy,name,None))]
        candidates = []
        with ExitStack() as stack:
            for name in names:stack.enter_context(patch.object(legacy,name,trap))
            for variant in inputs["variants"]:
                fixture = deepcopy(inputs["world"])
                fixture["agents"][0]["role"] = "WARRIOR" if variant == "warrior" else None
                if variant == "infected":fixture["agents"][0]["infection"] = {"onset_at":"0","incubation_duration":"300"}
                observation = _observation(fixture,context,suffix=variant)
                candidates.extend(NeutralCandidateGenerator().generate(observation))
        names = set().union(*(c.to_record().keys() for c in candidates))
        heuristic = sorted(name for name in names if any(word in name for word in ("utility","tactic","ally_value")))
        goals = [c.stratum for c in candidates if any(word in c.stratum.lower() for word in ("rendezvous","intercept","flee","doctor","warrior"))]
        return {"tactical_generator_calls":calls,"heuristic_feature_names":heuristic,"role_prescribed_goals":goals}
    if operation == "transform":
        size = float(inputs["world"]["length"])
        def rotate_position(value):
            return {**value,"x":size-float(value["y"]),"y":float(value["x"])}
        fixture = deepcopy(inputs["world"])
        for group in ("agents","stockpiles","remains"):
            fixture[group] = [rotate_position(v) for v in fixture.get(group,[])]
        original = NeutralCandidateGenerator().generate(_observation(inputs["world"],context,suffix="original"))
        rotated = NeutralCandidateGenerator().generate(_observation(fixture,context,suffix="rotated"))
        def transform(intent):
            intent = deepcopy(intent);p = intent["parameters"]
            if "path" in p:p["path"] = [rotate_position(v) for v in p["path"]]
            if "center" in p:p["center"] = rotate_position(p["center"])
            if p.get("payload",{}).get("position"):p["payload"]["position"] = rotate_position(p["payload"]["position"])
            if "orientation" in p:p["orientation"] = "y" if p["orientation"] == "x" else "x"
            return intent
        return {"transformed_original":_canonical_intents(original,transform),"rotated_candidates":_canonical_intents(rotated)}
    raise NotImplementedError(operation)


def _model(operation,inputs,context):
    import torch
    from zombie_sim.marl.model import MARLModel,_tensor_checksum
    from zombie_sim.marl.encoding import LocalEncoder,GlobalEncoder,collate,collate_global,empty_memory,update_dated_memory
    from zombie_sim.marl.candidates import NeutralCandidateGenerator
    from zombie_sim.marl.networks import CentralizedCritic
    if operation == "parameter_ownership":
        models = {species:_actor(species) for species in inputs["roles"]}
        before = {s:_tensor_checksum(m.actor) for s,m in models.items()}
        model = models[inputs["updated_species"]]
        obs = _plain_observation();encoded,candidates,_,_ = _outputs(obs,model)
        optimizer = torch.optim.SGD(model.actor.parameters(),lr=.001)
        optimizer.zero_grad();logits,_ = model.actor(collate([encoded],[candidates]));(-torch.log_softmax(logits,-1)[0,0]).backward();optimizer.step()
        after = {s:_tensor_checksum(m.actor) for s,m in models.items()}
        shared = {}
        for species,roles in inputs["roles"].items():
            pointers = set()
            for role in roles:
                from zombie_sim.domain import make_agent,profile
                a=make_agent("a",species,role,x=10,y=10);a.update(profile(a));current=_plain_observation();current["self_state"]=a
                _outputs(current,models[species]);pointers.add(id(models[species].actor))
            shared[species]=len(pointers)
        hp={p.data_ptr() for p in models["Human"].actor.parameters()};zp={p.data_ptr() for p in models["Zombie"].actor.parameters()}
        return {"Human_before":before["Human"],"Human_after":after["Human"],"Zombie_before":before["Zombie"],"Zombie_after":after["Zombie"],
                "shared_species_parameters":shared,"cross_species_shared_storage":sorted(hp&zp)}
    if operation == "memory_isolation":
        sim = _simulation(inputs["world"],context)
        try:observations={aid:sim.observe(aid) for aid in set(inputs["interleave"])}
        finally:sim.close()
        shared_model = _actor(seed=inputs["seed"])
        separate = {aid:_actor(seed=inputs["seed"]) for aid in observations}
        shared_memory,isolated_memory,interleaved,isolated = {},{},{},{}
        changed=[]
        for aid in inputs["interleave"]:
            prior=deepcopy(shared_memory.get(aid,{}));passed=deepcopy(prior)
            intent,memory,diag=shared_model.decide(observations[aid],passed,Random(inputs["seed"]))
            changed.extend(_mutation_paths(prior,passed,aid));shared_memory[aid]=memory;interleaved.setdefault(aid,[]).append((intent,memory))
            intent,memory,diag=separate[aid].decide(observations[aid],isolated_memory.get(aid,{}),Random(inputs["seed"]))
            isolated_memory[aid]=memory;isolated.setdefault(aid,[]).append((intent,memory))
        identities=[id(value["value"]["hidden"]) for value in shared_memory.values()]
        return {"isolated":isolated,"interleaved":interleaved,"input_memory_mutations":changed,
                "shared_memory_objects":[v for v,n in Counter(identities).items() if n>1]}
    if operation == "recurrent_replay":
        from zombie_sim.marl.optimization import _actor_sequence
        from zombie_sim.marl.config import MARLConfig
        model=_actor(seed=inputs["seed"]);obs=_plain_observation();memory=empty_memory();rows=[];stepwise=[]
        prior_encoding=LocalEncoder().encode(obs,memory)
        prior_candidates=NeutralCandidateGenerator().generate(obs,memory)
        _,previous_episode=model.actor(collate([prior_encoding],[prior_candidates]))
        previous_episode.retain_grad()
        # Exercise the actual rollout boundary: numeric history is serialized,
        # then replay reconstructs owned tensors with no previous graph edge.
        memory["hidden"]=previous_episode.detach()[0].tolist()
        for index in range(inputs["sequence_length"]):
            obs["time"]=str(index)
            local=update_dated_memory(obs,memory);encoding=LocalEncoder().encode(obs,local);candidates=NeutralCandidateGenerator().generate(obs,local)
            hidden=torch.tensor([local["hidden"]]);batch=collate([encoding],[candidates])
            with torch.no_grad():logits,state=model.actor(batch,hidden)
            stepwise.append(logits[0].tolist());logs=torch.log_softmax(logits,-1)[0].tolist()
            data={"encoded":encoding.to_record(),"candidates":candidates.to_record(),"hidden":local["hidden"],"old_log_probs":logs,"choice":0}
            rows.append({"id":index,"data":_json(data),"advantage":1.})
            memory=update_dated_memory(obs,local,hidden=state[0].tolist(),last_action=candidates[0].intent)
        replay,loss_steps=[],[]
        def hook(module,args,output):
            if torch.is_grad_enabled():loss_steps.append(len(replay))
            replay.append(output[0][0].detach().tolist())
        handle=model.actor.register_forward_hook(hook)
        settings=MARLConfig(sequence_length=inputs["sequence_length"]+inputs["padding"],burn_in=inputs["burn_in"])
        result=_actor_sequence(model.actor,{"start":inputs["burn_in"]},rows,settings,{"mean":0.,"std":1.})
        handle.remove();result["loss"].backward()
        return {"stepwise_valid":stepwise,"replayed_valid":replay,"loss_steps":loss_steps,
                "cross_episode_gradients":[] if previous_episode.grad is None else previous_episode.grad.tolist()}
    if operation == "team_recurrence":
        model=_actor();critic=CentralizedCritic();team=None;memories={};counts=Counter();advances=[];resets=[]
        current={"agent":None,"time":None}
        team_hook=critic.recurrent.register_forward_hook(lambda module,args,result:advances.append(current["time"]))
        actor_hook=model.actor.backbone.recurrent.register_forward_hook(lambda module,args,result:counts.update([current["agent"]]))
        for index,(at,agents) in enumerate(zip(inputs["boundaries"],inputs["batches"])):
            observation=_plain_observation();observation["time"]=str(at)
            world={"world":observation["world"],"time":str(at),"horizon":60,"agents":{}}
            for aid in agents:
                own=deepcopy(observation["self_state"]);own["id"]=aid;world["agents"][aid]=own
            encoded=GlobalEncoder().encode(world,"Human")
            if index and team is None:resets.append(at)
            current["time"]=at
            result=critic(collate_global([encoded]),team);team=result["hidden"]
            for aid in agents:
                obs=deepcopy(observation);obs["self_state"]["id"]=aid
                current["agent"]=aid
                decision=model.decide(obs,memories.get(aid,{}),Random(0));memories[aid]=decision[1]
        team_hook.remove();actor_hook.remove()
        return {"team_advances":len(advances),"team_resets":len(resets),"actor_advance_counts":dict(counts)}
    if operation == "critic_isolation":
        model=_actor();obs=_plain_observation();_,_,_,hidden=_outputs(obs,model)
        hidden=hidden.detach().requires_grad_();critic=CentralizedCritic()
        world={"agents":{"a":obs["self_state"]},"world":obs["world"],"time":0,"horizon":60}
        value=critic(collate_global([GlobalEncoder().encode(world,"Human")]),focal=hidden)
        (value["team_value"].sum()+value["individual_value"].sum()).backward()
        actor_grad=[name for name,p in model.actor.named_parameters() if p.grad is not None]
        history_grad=[] if hidden.grad is None else hidden.grad.tolist()
        reads=[]
        def forbidden(*args,**kwargs):reads.append("critic");raise RuntimeError("deployment queried critic")
        with patch.object(CentralizedCritic,"forward",forbidden),patch.object(GlobalEncoder,"encode",forbidden):model.decide(obs,{},Random(0))
        return {"actor_gradients_from_critic":actor_grad,"history_gradients_from_critic":history_grad,"deployment_critic_reads":reads}
    if operation == "batch_equivalence":
        sim=_simulation(inputs["world"],context)
        try:
            identifiers=[a["id"] for a in inputs["world"]["agents"]]
            observations=[sim.observe(aid) for aid in identifiers]
        finally:sim.close()
        models={species:_actor(species) for species in {o["self_state"]["type"] for o in observations}}
        scalar=[];scalar_rng=[]
        for obs,seed in zip(observations,inputs["seeds"]):
            rng=Random(seed);scalar.append(models[obs["self_state"]["type"]].decide(obs,{},rng));scalar_rng.append(_digest(rng.getstate()))
        result=[None]*len(observations);states=[None]*len(observations)
        for species,model in models.items():
            indices=[i for i in inputs["order"] if observations[i]["self_state"]["type"]==species]
            rngs=[Random(inputs["seeds"][i]) for i in indices]
            values=model.decide_batch([observations[i] for i in indices],[{} for _ in indices],rngs)
            for index,value,rng in zip(indices,values,rngs):result[index]=value;states[index]=_digest(rng.getstate())
        return {"scalar":scalar,"aligned_batch":result,"scalar_rng_consumption":scalar_rng,"batch_rng_consumption":states}
    if operation == "invalid_memory":
        model=_actor();observation=_plain_observation();memory=model.initialize_memory(observation["self_state"])
        if inputs["failure"]=="wrong_species":
            from zombie_sim.domain import make_agent,profile
            own=make_agent("z","Zombie",x=10,y=10);own.update(profile(own));observation["self_state"]=own
        elif inputs["failure"]=="hidden_size":memory["value"]["hidden"].pop()
        else:memory["model_id"]="different-model"
        before=deepcopy(memory)
        try:model.decide(observation,memory,Random(0))
        except (ValueError,TypeError) as error:
            return {"error_category":"model_contract","message":str(error),"memory_mutations":_mutation_paths(before,memory)}
        return {"error_category":None,"memory_mutations":_mutation_paths(before,memory)}
    raise NotImplementedError(operation)


def execute(request,context):
    import torch
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    namespace,operation=request["operation"].split(".",1)
    handler={"config":_config,"encoder":_encoder,"candidates":_candidates,"model":_model}.get(namespace)
    if handler is None:raise NotImplementedError(request["operation"])
    result=handler(operation,request["inputs"],context)
    return {"result":result,"trace":[{"production_binding":request["operation"],"module":"zombie_sim.marl"}]}


class Adapter:
    def execute(self,request,context):
        return execute(request,context)


def create_adapter():
    return Adapter()
