"""Versioned local allowlists and a separate training-only global encoder.

Numeric measurements use fixed physical scales, presence bits and overflow
bits. IDs are retained only by the dated cache/intent codec, never by tensors.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import math

from .candidates import ACTION_NAMES, CANDIDATE_DIM, number, record, rows, _segments, _xy
from ..domain import RESOURCES, capabilities, profile
from ..domain_model.profiles import PROFILE_FIELD_ORDER

ENCODER_VERSION = "local-entities-v1"
MEMORY_VERSION = "marl-private-memory-v1"
ENTITY_DIM, SELF_DIM, GLOBAL_DIM, HIDDEN_SIZE = 320, 384, 128, 128
BLOCKS = ("agents", "barriers", "resources", "signals", "history")
CAPS = {"agents":64,"barriers":64,"resources":32,"signals":32,"history":128}
ROLES = (None,"DOCTOR","WARRIOR","SCOUT","ENGINEER","TYRANT","RUNNER","SPITTER","SCREAMER")
SPECIES_ROLES = {"Human":(None,"DOCTOR","WARRIOR","SCOUT","ENGINEER"),
                 "Zombie":(None,"TYRANT","RUNNER","SPITTER","SCREAMER")}
SIGNALS = ("WARNING","REQUEST_HELP","RESOURCE_REPORT","DIRECTION","TARGET_REPORT","RALLY","HUNT_CUE","NOISE")
EFFECTS = ("guard","recon","prophylaxis","rally","rallied")
PROBABILITIES = {"combat_skill","medical_skill","infection_resistance","infection_resistance_effective",
                 "attack_skill","virulence","spit_potency","prophylaxis_resistance","rally_hit_bonus",
                 "base_damage_resistance","damage_resistance","guard_resistance","rally_bonus","infection_progress"}
NUMERIC_FIELDS = tuple(dict.fromkeys(("life","stamina","hunger","infection_progress","spit_charges","reserved_charges")+
                                   PROFILE_FIELD_ORDER+("speed","sense_r","damage_resistance","rally_bonus","infection_resistance_effective")))
SCALES = {key:1. if key in PROBABILITIES else 1800. if "duration" in key or "interval" in key else
          10. if "speed" in key or key in ("movement_cost","rest_rate","hunger_rate","dash_multiplier") else 100.
          for key in NUMERIC_FIELDS}


class TrainingNormalizer:
    """Optional scalar standardization fitted once on a declared training set.

    The v1 actor uses SCALES instead. This independent codec is available for
    explicitly declared experiments; evaluation only calls the pure transform.
    """
    version = "training-normalizer-v1"

    def __init__(self):
        self.count = 0
        self.mean = 0.
        self.variance = 0.
        self.fit_partitions = []

    def fit(self, values, *, partition):
        if partition != "train":
            raise ValueError("Normalization may be fitted on the train partition only")
        if self.count:
            raise ValueError("Fitted normalization statistics are frozen")
        data = tuple(number(value) for value in values)
        if not data:
            raise ValueError("A normalization fit requires training measurements")
        self.count = len(data)
        self.mean = math.fsum(data)/self.count
        self.variance = math.fsum((value-self.mean)**2 for value in data)/self.count
        if not math.isfinite(self.mean) or not math.isfinite(self.variance):
            self.count = 0
            raise ValueError("Normalization statistics must be finite")
        self.fit_partitions.append(partition)
        return self

    def transform(self, values):
        if not self.count:
            raise ValueError("Fit training normalization before transforming data")
        scale = math.sqrt(max(self.variance,1e-12))
        return [(number(value)-self.mean)/scale for value in values]

    def to_record(self):
        return {"version":self.version,"count":self.count,"mean":self.mean,"variance":self.variance,
                "fit_partitions":list(self.fit_partitions)}

    @classmethod
    def from_record(cls, value):
        if value.get("version") != cls.version or value.get("fit_partitions") != ["train"]:
            raise ValueError("Unsupported or untrusted normalization provenance")
        result = cls()
        result.count = value["count"]
        result.mean,result.variance = number(value["mean"]),number(value["variance"])
        if isinstance(result.count,bool) or not isinstance(result.count,int) or result.count < 1 or result.variance < 0:
            raise ValueError("Invalid normalization statistics")
        result.fit_partitions = list(value["fit_partitions"])
        return result


def _scalar(value, scale=1.):
    if value is None:
        return [0.,0.,0.]
    scaled = number(value)/scale
    return [max(-1.,min(1.,scaled)),1.,float(abs(scaled)>1)]


def _fit(values, size):
    if len(values)>size:
        raise ValueError(f"Encoder schema overflow: {len(values)} > {size}")
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Non-finite encoded local measurement")
    return tuple(values+[0.]*(size-len(values)))


def _effect_rows(agent):
    return rows(agent.get("effects",{}))


def _header(kind):
    return [float(kind == name) for name in ("agent","barrier","stockpile","remains","signal","report")]


def _relative(value, origin):
    return _scalar(number(value["x"])-origin[0] if value.get("x") is not None else None,100)+_scalar(number(value["y"])-origin[1] if value.get("y") is not None else None,100)


def _agent_vector(agent, own, now, *, roles=True):
    values = _header("agent")
    values.extend(float(agent.get("type") == kind) for kind in ("Human","Zombie"))
    values.extend(float(roles and agent.get("role") == role) for role in ROLES)
    values.extend(float(agent.get("current_action") == action) for action in ACTION_NAMES)
    values.append(float(agent.get("type") == own.get("type")))
    values.extend(_relative(agent,_xy(own)))
    for key in NUMERIC_FIELDS:
        values.extend(_scalar(agent.get(key),SCALES[key]))
    for resource in RESOURCES:
        values.extend(_scalar(agent.get("inventory",{}).get(resource) if "inventory" in agent else None,100))
        values.extend(_scalar(agent.get("reserved",{}).get(resource) if "reserved" in agent else None,100))
    values.append(float("cooldowns" in agent))
    values.extend(min(1.,max(0.,number(agent.get("cooldowns",{}).get(action,0))-now)/1800) for action in ACTION_NAMES)
    for kind in EFFECTS:
        effects = [effect for effect in _effect_rows(agent) if effect.get("kind",effect.get("type")) == kind]
        effect = max(effects,key=lambda e:number(e.get("end_at",e.get("expires_at",0))),default={})
        values.extend(_scalar(effect.get("value",effect.get("magnitude"))))
        values.append(min(1.,max(0.,number(effect.get("end_at",effect.get("expires_at",0)))-now)/1800))
    values.extend(_scalar(max(0.,number(agent["conversion_due_at"])-now) if agent.get("conversion_due_at") is not None else None,1800))
    return _fit(values,ENTITY_DIM)


def _object_vector(value, kind, own, now):
    vector = _header(kind)
    vector.extend(_relative(value,_xy(own)))
    vector.extend(float(value.get("type") == item) for item in ("Gate","Barricade","Obstacle","Wall"))
    vector.extend(float(value.get("mode") == item) for item in ("OPEN","CLOSED","BREACHED"))
    for key in ("integrity","max_integrity","biomass","reserved_biomass"):
        vector.extend(_scalar(value.get(key),100))
    for resource in RESOURCES:
        for field in ("inventory","reserved","available"):
            vector.extend(_scalar(value.get(field,{}).get(resource) if field in value else None,100))
    if "segment" in value:
        for x,y in value["segment"]:
            vector.extend(_scalar(x-number(own["x"]),100)+_scalar(y-number(own["y"]),100))
    return _fit(vector,ENTITY_DIM)


def _signal_vector(value, own, now):
    vector = _header("signal")
    kind = value.get("kind")
    vector.extend(float(kind == name) for name in SIGNALS)
    vector.extend([float(value.get("sender_type_at_emission") == own.get("type")),float(kind == "NOISE")])
    emission = value.get("position_at_emission")
    for coordinate,origin in zip(_xy(emission) if emission is not None else (None,None),_xy(own)):
        vector.extend(_scalar(coordinate-origin if coordinate is not None else None,100))
    vector.extend(_scalar(now-number(value.get("emitted_at",now)),1800))
    vector.extend(_scalar(max(0.,number(value.get("expires_at",now))-now),1800))
    # Opponent noise can never smuggle a payload into the actor representation.
    payload = value.get("payload",{}) if kind != "NOISE" and value.get("sender_type_at_emission",own.get("type")) == own.get("type") else {}
    location = payload.get("position")
    for coordinate,origin in zip(_xy(location) if location is not None else (None,None),_xy(own)):
        vector.extend(_scalar(coordinate-origin if coordinate is not None else None,100))
    vector.extend(_scalar(now-number(payload["observed_at"]) if payload.get("observed_at") is not None else None,1800))
    vector.extend(float(payload.get("resource",payload.get("resource_type")) == resource) for resource in RESOURCES)
    vector.extend(_scalar(payload.get("quantity"),100))
    vector.extend(float(payload.get("type") == species) for species in ("Human","Zombie"))
    return _fit(vector,ENTITY_DIM)


def _sanitize(value, kind):
    allowed = {"id","x","y","type","role","current_action","status","action_state","conversion_due_at"}
    allowed.update(NUMERIC_FIELDS)
    result = {key:record(value[key]) for key in allowed if key in value}
    for field in ("inventory","reserved","available"):
        if field in value:
            result[field] = {key:number(value[field][key]) for key in RESOURCES if key in value[field]}
    if "cooldowns" in value:
        result["cooldowns"] = {key:record(value["cooldowns"][key]) for key in ACTION_NAMES if key in value["cooldowns"]}
    if "effects" in value:
        result["effects"] = [{key:record(effect[key]) for key in ("kind","type","value","magnitude","expires_at","start_at","end_at") if key in effect}
                             for effect in _effect_rows(value) if effect.get("kind",effect.get("type")) in EFFECTS]
    for key in ("mode","integrity","max_integrity","biomass","reserved_biomass","resource","quantity"):
        if key in value:
            result[key] = record(value[key])
    if kind == "barrier":
        result["visible_segments"] = record(_segments(value))
    return result


def empty_memory():
    return {"version":MEMORY_VERSION,"hidden":[0.]*HIDDEN_SIZE,"cache":[],"last_time":None,"last_action":None,"last_outcome":None}


def validate_memory(memory):
    if not memory:
        return empty_memory()
    memory = record(memory)
    if memory.get("version") != MEMORY_VERSION:
        raise ValueError("Incompatible MARL private-memory schema")
    if len(memory.get("hidden",())) != HIDDEN_SIZE or len(memory.get("cache",())) > CAPS["history"]:
        raise ValueError("Invalid MARL memory dimensions")
    if not all(math.isfinite(float(v)) and abs(float(v)) <= 1.000001 for v in memory["hidden"]):
        raise ValueError("Private recurrent memory must be a finite GRU state in [-1,1]")
    json.dumps(memory,allow_nan=False)
    return memory


def apply_ablations(observation, memory=None, ablations=None):
    """Remove channels before both factual caching and action proposal."""
    observation,memory = record(observation),validate_memory(memory)
    ablations = dict(ablations or {})
    disabled = lambda name: ablations.get("no_"+name,False) or ablations.get(name,True) is False
    if disabled("memory"):
        memory = empty_memory()
    if disabled("gru"):
        memory["hidden"] = [0.]*HIDDEN_SIZE
    if disabled("cache"):
        memory["cache"] = []
    if disabled("signals"):
        observation["received_signals"] = []
        memory["cache"] = [entry for entry in memory["cache"] if entry.get("provenance") != "signal"]
    return observation,memory


def _cache_identifier(value):
    return str(value["id"]) if value.get("id") is not None else json.dumps([value.get("x"),value.get("y")],separators=(",",":"))


def update_dated_memory(observation, memory=None, hidden=None, last_action=None):
    observation = record(observation)
    memory = validate_memory(memory)
    now = observation.get("time","0")
    own = observation["self_state"]
    entries = {}
    for entry in memory["cache"]:
        if number(entry.get("observed_at",0)) <= number(now):
            value = _sanitize(entry.get("record",{}),entry.get("kind"))
            entries[(entry.get("kind"),_cache_identifier(value))] = {"kind":entry.get("kind"),"record":value,
                "observed_at":str(entry.get("observed_at",0)),"received_at":str(entry.get("received_at",entry.get("observed_at",0))),
                "provenance":entry.get("provenance","direct"),"report_expires_at":entry.get("report_expires_at")}
    environment = observation.get("local_environment",{})
    for kind,collection in (("agent",rows(observation.get("local_agents",{}))),
                            ("barrier",rows(environment.get("barriers",{}))),
                            ("stockpile",rows(environment.get("stockpiles",{}))),
                            ("remains",rows(environment.get("remains",{})))):
        for value in collection:
            clean = _sanitize(value,kind)
            entries[(kind,_cache_identifier(value))] = {"kind":kind,"record":clean,"observed_at":str(now),"received_at":str(now),"provenance":"direct"}
    for signal in observation.get("received_signals",()):
        payload = signal.get("payload",{})
        if signal.get("kind") == "NOISE" or signal.get("sender_type_at_emission",own["type"]) != own["type"] or number(signal.get("expires_at",number(now)+1)) <= number(now) or payload.get("position") is None or payload.get("observed_at") is None or number(payload["observed_at"]) > number(now):
            continue
        x,y = _xy(payload["position"])
        value = {"x":x,"y":y}
        if payload.get("entity_id") is not None:
            value["id"] = str(payload["entity_id"])
        value.update({key:record(payload[key]) for key in ("type","quantity","resource") if key in payload})
        if "resource_type" in payload and "resource" not in value:
            value["resource"] = payload["resource_type"]
        entries[("report",_cache_identifier(value))] = {"kind":"report","record":value,"observed_at":str(payload["observed_at"]),
            "received_at":str(now),"provenance":"signal","report_expires_at":str(signal.get("expires_at",now))}
    def key(entry):
        value = entry["record"]
        distance = math.dist(_xy(own),_xy(value)) if "x" in value else math.inf
        return (-number(entry["observed_at"]),distance,entry["kind"],json.dumps(value,sort_keys=True))
    memory["cache"] = sorted(entries.values(),key=key)[:CAPS["history"]]
    if hidden is not None:
        memory["hidden"] = [float(v) for v in hidden]
    if last_action is not None:
        memory["last_action"] = record(last_action)
        memory["last_time"] = str(now)
    return validate_memory(memory)


@dataclass(frozen=True)
class EncodedObservation:
    self_features: tuple[float,...]
    role_id: int
    blocks: dict
    audit: dict

    def to_record(self):
        return {"version":ENCODER_VERSION,"self_features":list(self.self_features),"role_id":self.role_id,
                "blocks":record(self.blocks),"audit":record(self.audit)}

    @classmethod
    def from_record(cls, value):
        if value.get("version") != ENCODER_VERSION:
            raise ValueError("Incompatible local encoding")
        features = tuple(map(float,value["self_features"]))
        blocks = {name:tuple(tuple(map(float,row)) for row in value["blocks"][name]) for name in BLOCKS}
        if len(features) != SELF_DIM or any(len(row) != ENTITY_DIM for group in blocks.values() for row in group):
            raise ValueError("Invalid local encoding dimensions")
        if not all(math.isfinite(v) for v in features) or not all(math.isfinite(v) for group in blocks.values() for row in group for v in row):
            raise ValueError("Stored local features must be finite")
        return cls(features,int(value["role_id"]),blocks,record(value.get("audit",{})))


class LocalEncoder:
    version = ENCODER_VERSION

    def __init__(self, *, caps=None):
        self.caps = {**CAPS,**(caps or {})}
        if any(int(value)<1 for value in self.caps.values()):
            raise ValueError("Encoder caps must be positive")

    def encode(self, observation, memory=None, ablations=None):
        observation = record(observation)
        memory = validate_memory(memory)
        ablations = dict(ablations or {})
        disabled = lambda name: ablations.get("no_"+name,False) or ablations.get(name,True) is False
        own = observation["self_state"]
        now = number(observation.get("time",0))
        role_values = SPECIES_ROLES[own["type"]]
        role = 0 if disabled("roles") else role_values.index(own.get("role"))
        blocks = {name:[] for name in BLOCKS}
        def ordered(values):
            return sorted(values,key=lambda value:(math.dist(_xy(own),_xy(value)) if "x" in value else 0.,
                                                   json.dumps(_sanitize(value,"entity"),sort_keys=True)))
        all_agents = ordered(rows(observation.get("local_agents",{})))
        blocks["agents"] = [_agent_vector(value,own,now,roles=not disabled("roles")) for value in all_agents]
        environment = observation.get("local_environment",{})
        barrier_records = []
        for barrier in rows(environment.get("barriers",{})):
            for segment in _segments(barrier):
                barrier_records.append({**{key:value for key,value in barrier.items() if key != "footprint"},"segment":segment,
                                        "x":sum(p[0] for p in segment)/2,"y":sum(p[1] for p in segment)/2})
        blocks["barriers"] = [_object_vector(value,"barrier",own,now) for value in ordered(barrier_records)]
        resource_records = [(kind,value) for kind,collection in (("stockpile","stockpiles"),("remains","remains")) for value in rows(environment.get(collection,{}))]
        resource_records.sort(key=lambda pair:(math.dist(_xy(own),_xy(pair[1])),pair[0],json.dumps(_sanitize(pair[1],pair[0]),sort_keys=True)))
        blocks["resources"] = [_object_vector(value,kind,own,now) for kind,value in resource_records]
        if not disabled("signals"):
            live = [value for value in observation.get("received_signals",()) if number(value.get("expires_at",now+1)) > now]
            blocks["signals"] = sorted((_signal_vector(value,own,now) for value in live))
        if not disabled("memory"):
            for entry in memory["cache"]:
                if disabled("signals") and entry.get("provenance") == "signal":
                    continue
                value,kind = entry["record"],entry["kind"]
                if kind == "agent":
                    token = list(_agent_vector(value,own,now,roles=not disabled("roles")))
                else:
                    if kind == "barrier" and value.get("visible_segments"):
                        segment = _segments(value)[0]
                        value = {**value,"segment":segment,"x":sum(p[0] for p in segment)/2,"y":sum(p[1] for p in segment)/2}
                    token = list(_object_vector(value,kind,own,now))
                # Dedicated trailing history coordinates do not replace facts.
                token[-8:] = _scalar(max(0.,now-number(entry["observed_at"])),1800)+[float(entry.get("provenance") == "signal"),
                    float(number(entry["observed_at"]) < now),1.,0.,0.]
                blocks["history"].append(tuple(token))
        counts = {name:len(values) for name,values in blocks.items()}
        blocks = {name:tuple(values[:self.caps[name]]) for name,values in blocks.items()}
        self_values = list(_agent_vector(own,own,now,roles=not disabled("roles")))
        overflow_agents = all_agents[self.caps["agents"]:]
        # Twelve reserved self-token slots expose overflow by species and role.
        self_values[-12:] = [min(1.,sum(a.get("type") == kind and a.get("role") == role for a in overflow_agents)/64)
                             for kind in ("Human","Zombie") for role in SPECIES_ROLES[kind]]+[
                             min(1.,sum(a.get("type") == kind for a in overflow_agents)/64) for kind in ("Human","Zombie")]
        self_values.extend(float(action in capabilities(own)) for action in ACTION_NAMES)
        horizon = number(observation.get("task_horizon",observation.get("horizon",now)))
        self_values.extend(_scalar(now,1800)+_scalar(max(0.,horizon-now),1800))
        width,height = number(observation.get("world",{}).get("length",0)),number(observation.get("world",{}).get("width",0))
        for distance in (number(own["x"]),width-number(own["x"]),number(own["y"]),height-number(own["y"])):
            self_values.extend(_scalar(distance,1000))
        self_values.extend(_scalar(now-number(memory["last_time"]) if memory.get("last_time") is not None else None,1800))
        self_values.extend(min(1.,counts[name]/self.caps[name]) for name in BLOCKS)
        self_values.extend(float(counts[name]>self.caps[name]) for name in BLOCKS)
        last = (memory.get("last_action") or {}).get("action") if not disabled("memory") else None
        # The action index is a vocabulary code, never an identity code.
        self_values.extend([ACTION_NAMES.index(last)/len(ACTION_NAMES) if last in ACTION_NAMES else 0.,float(last in ACTION_NAMES)])
        outcomes = ("ADMITTED","REJECTED","SUCCEEDED","MISSED","FAILED_PRECONDITION","CANCELLED_BY_DEATH","CANCELLED_BY_CONVERSION","CANCELLED_BY_CONFLICT","PARTIAL_BLOCKED")
        outcome = memory.get("last_outcome") if not disabled("memory") else None
        self_values.extend([outcomes.index(outcome)/len(outcomes) if outcome in outcomes else 0.,float(outcome in outcomes)])
        audit = {"observed_counts":counts,"retained_counts":{name:len(values) for name,values in blocks.items()},
                 "overflow_by_type_role":dict(Counter(f"{a.get('type')}:{a.get('role')}" for a in all_agents[self.caps["agents"]:])),
                 "scales":"fixed-physical-v1","ablations":ablations}
        return EncodedObservation(_fit(self_values,SELF_DIM),role,blocks,audit)


def collate(encodings, candidate_sets, device="cpu"):
    import torch
    if len(encodings) != len(candidate_sets) or not encodings:
        raise ValueError("A nonempty aligned batch is required")
    result = {"self_features":torch.tensor([e.self_features for e in encodings],dtype=torch.float32,device=device),
              "role_ids":torch.tensor([e.role_id for e in encodings],dtype=torch.long,device=device)}
    for name in BLOCKS:
        size = max(1,max(len(e.blocks[name]) for e in encodings))
        result[name] = torch.tensor([list(e.blocks[name])+[(0.,)*ENTITY_DIM]*(size-len(e.blocks[name])) for e in encodings],dtype=torch.float32,device=device)
        result[name+"_mask"] = torch.tensor([[True]*len(e.blocks[name])+[False]*(size-len(e.blocks[name])) for e in encodings],dtype=torch.bool,device=device)
    size = max(len(c) for c in candidate_sets)
    result["candidates"] = torch.tensor([[c.features for c in candidates]+[(0.,)*CANDIDATE_DIM]*(size-len(candidates)) for candidates in candidate_sets],dtype=torch.float32,device=device)
    result["candidate_mask"] = torch.tensor([[c.valid for c in candidates]+[False]*(size-len(candidates)) for candidates in candidate_sets],dtype=torch.bool,device=device)
    return result


@dataclass(frozen=True)
class GlobalEncodedObservation:
    features: tuple
    grid: tuple
    entities: tuple

    def to_record(self):
        return {"version":"global-critic-v1","features":record(self.features),"grid":record(self.grid),"entities":record(self.entities)}

    @classmethod
    def from_record(cls,value):
        if value.get("version") != "global-critic-v1":
            raise ValueError("Incompatible global critic encoding")
        return cls(tuple(value["features"]),tuple(tuple(tuple(cell) for cell in row) for row in value["grid"]),tuple(tuple(row) for row in value["entities"]))


class GlobalEncoder:
    """Training-only present-state summary; never called by MARLModel."""
    version = "global-critic-v1"

    def encode(self, world, species, policy_versions=None):
        world = record(world)
        now = number(world.get("time",0))
        horizon = number(world.get("task_horizon",world.get("horizon",now)))
        bounds = world.get("world",{})
        width,height = max(1.,number(bounds.get("length",1))),max(1.,number(bounds.get("width",1)))
        agents = rows(world.get("agents",{}))
        grid = [[[0.]*8 for _ in range(16)] for _ in range(16)]
        entities = []
        focal = {"type":species,"x":width/2,"y":height/2}
        def cell(value):
            return grid[min(15,max(0,int(number(value.get("y"))/height*16)))][min(15,max(0,int(number(value.get("x"))/width*16)))]
        for agent in agents:
            resolved = {**agent,**profile(agent,str(now))}
            episode = world.get("episodes",{}).get(agent.get("infection_episode"),{})
            if episode:
                resolved["conversion_due_at"] = episode.get("conversion_due_at")
                resolved["infection_progress"] = max(0.,min(1.,(now-number(episode.get("onset_at",now)))/max(1e-9,number(episode.get("incubation_duration",300)))))
            active = world.get("occurrences",{}).get(agent.get("active_action"),{})
            resolved["current_action"] = active.get("action",agent.get("current_action"))
            entities.append(_agent_vector(resolved,focal,now))
            if number(agent.get("life")) > 0:
                c = cell(agent); index = int(agent.get("type") == "Zombie")
                c[index] += .01; c[index+2] += number(agent.get("life"))/10000
                c[4] += .01*bool(agent.get("infection_episode")); c[7] += .01*bool(agent.get("active_action"))
        for kind,collection in (("stockpile","stockpiles"),("remains","remains")):
            for value in rows(world.get(collection,{})):
                entities.append(_object_vector(value,kind,focal,now))
                cell(value)[5] += (sum(value.get("inventory",{}).values())+number(value.get("biomass")))/100
        for value in rows(world.get("barriers",{})):
            footprint = value.get("footprint")
            if footprint:
                if isinstance(footprint,dict):
                    footprint = [footprint[k] for k in ("xmin","ymin","xmax","ymax")]
                x0,y0,x1,y1 = map(number,footprint)
                center = {**value,"x":(x0+x1)/2,"y":(y0+y1)/2,"segment":((x0,y0),(x1,y1))}
                entities.append(_object_vector(center,"barrier",focal,now))
                cell(center)[6] += .01
        features = _scalar(now,1800)+_scalar(max(0.,horizon-now),1800)+_scalar(width,1000)+_scalar(height,1000)
        for kind in ("Human","Zombie"):
            group = [agent for agent in agents if agent.get("type") == kind and number(agent.get("life"))>0]
            features.extend(_scalar(len(group),1000))
            for role in SPECIES_ROLES[kind]:
                features.extend(_scalar(sum(a.get("role") == role for a in group),1000))
            for key in ("life","stamina","hunger"):
                features.extend(_scalar(sum(number(a.get(key)) for a in group),100000))
            features.extend(_scalar(sum(bool(a.get("infection_episode")) for a in group),1000))
            features.extend(_scalar(sum(bool(a.get("active_action")) for a in group),1000))
        for action in ACTION_NAMES:
            occurrences = [v for v in rows(world.get("occurrences",{})) if v.get("action") == action and v.get("result") == "IN_PROGRESS"]
            features.append(min(1.,sum(max(0.,number(v.get("planned_end",now))-now) for v in occurrences)/1800))
        for kind in ("Human","Zombie"):
            tag = str((policy_versions or {}).get(kind,"unknown"))
            features.extend(byte/255 for byte in sha256(tag.encode()).digest()[:4])
        features.extend([float(species == "Human"),float(species == "Zombie")])
        return GlobalEncodedObservation(_fit(features,GLOBAL_DIM),tuple(tuple(tuple(min(1.,v) for v in c) for c in row) for row in grid),tuple(sorted(entities)))


def collate_global(encodings, device="cpu"):
    import torch
    if not encodings:
        raise ValueError("Global batch cannot be empty")
    size = max(1,max(len(e.entities) for e in encodings))
    return {"features":torch.tensor([e.features for e in encodings],dtype=torch.float32,device=device),
            "grid":torch.tensor([e.grid for e in encodings],dtype=torch.float32,device=device),
            "entities":torch.tensor([list(e.entities)+[(0.,)*ENTITY_DIM]*(size-len(e.entities)) for e in encodings],dtype=torch.float32,device=device),
            "entity_mask":torch.tensor([[True]*len(e.entities)+[False]*(size-len(e.entities)) for e in encodings],dtype=torch.bool,device=device)}
