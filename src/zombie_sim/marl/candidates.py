"""Observation-only, unscored proposals for the complete ontology vocabulary.

The engine remains the authority on occluded geometry and simultaneous claims.
Coordinates, quantities and durations below are a declared discretization, not
an enumeration of every continuous action admitted by the ontology.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
import json
import math

from ..domain import RESOURCES, capabilities, profile
from ..entities import ActionIntent
from ..geometry import blocking, contains, segment_intersects
from ..registry import ACTIONS

ACTION_NAMES = tuple(sorted(ACTIONS))
CANDIDATE_DIM = 64
CANDIDATE_VERSION = "neutral-candidates-v1"
SIGNAL_KINDS = ("WARNING", "REQUEST_HELP", "RESOURCE_REPORT", "DIRECTION")


def number(value, default=0.0):
    if value is None:
        return default
    result = float(Fraction(str(value)))
    if not math.isfinite(result):
        raise ValueError("Local values must be finite")
    return result


def record(value):
    if hasattr(value, "to_record"):
        return value.to_record()
    if isinstance(value, Mapping):
        return {str(k): record(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [record(v) for v in value]
    return value


def rows(value):
    return list(value.values()) if isinstance(value, Mapping) else list(value or ())


def _xy(value):
    if "position" in value:
        value = value["position"]
    return (number(value["x"]), number(value["y"])) if isinstance(value, Mapping) else tuple(map(number, value))


def _segments(barrier):
    # Never reconstruct an unobserved rectangle from a partially visible face.
    return [tuple(_xy(p) for p in segment) for segment in barrier.get("visible_segments", ())]


def _nearest(origin, barrier):
    points = []
    for a, b in _segments(barrier):
        dx, dy = b[0] - a[0], b[1] - a[1]
        denominator = dx * dx + dy * dy
        t = 0 if not denominator else max(0., min(1., ((origin[0]-a[0])*dx + (origin[1]-a[1])*dy)/denominator))
        points.append((a[0]+t*dx, a[1]+t*dy))
    return min(points, key=lambda p: math.dist(origin, p)) if points else None


def _crosses(a, b, segments):
    return any(segment_intersects(a, b, (min(u[0],v[0]), min(u[1],v[1]), max(u[0],v[0]), max(u[1],v[1])))
               for u, v in segments)


@dataclass(frozen=True)
class Candidate:
    intent: ActionIntent
    features: tuple[float, ...]
    valid: bool = True
    stratum: str = ""

    def to_record(self):
        return {"intent": self.intent.to_record(), "features": list(self.features),
                "valid": self.valid, "stratum": self.stratum}

    @classmethod
    def from_record(cls, value):
        features = tuple(map(float, value["features"]))
        if len(features) != CANDIDATE_DIM or not all(math.isfinite(v) for v in features):
            raise ValueError("Incompatible candidate feature vector")
        return cls(ActionIntent(**value["intent"]), features, bool(value.get("valid", True)), value.get("stratum", ""))


@dataclass(frozen=True)
class CandidateSet:
    candidates: tuple[Candidate, ...]
    audit: dict

    def __len__(self):
        return len(self.candidates)

    def __iter__(self):
        return iter(self.candidates)

    def __getitem__(self, index):
        return self.candidates[index]

    def to_record(self):
        return {"version": CANDIDATE_VERSION, "candidates": [c.to_record() for c in self], "audit": record(self.audit)}

    @classmethod
    def from_record(cls, value):
        if value.get("version") != CANDIDATE_VERSION:
            raise ValueError("Incompatible candidate codec")
        return cls(tuple(Candidate.from_record(c) for c in value["candidates"]), record(value.get("audit", {})))


class CandidateCodec:
    version = CANDIDATE_VERSION
    feature_dim = CANDIDATE_DIM

    @staticmethod
    def decode(candidate):
        return candidate.intent.to_record() if isinstance(candidate, Candidate) else Candidate.from_record(candidate).intent.to_record()

    @staticmethod
    def encode(candidate):
        return candidate.to_record()

    @staticmethod
    def pack_intent(intent):
        """Preserve exact rational strings and dated provenance during replay."""
        value = record(intent)
        if not isinstance(value,dict) or value.get("action") not in ACTION_NAMES or not isinstance(value.get("parameters",{}),dict):
            raise ValueError("Typed action intent requires a known action and parameter mapping")
        if set(value)-{"action","actor","target","parameters","observed_at"}:
            raise ValueError("Unsupported intent provenance field")
        # JSON checks finiteness without converting exact clocks or coordinates.
        detached = json.loads(json.dumps(value,allow_nan=False))
        return {"version":CANDIDATE_VERSION,"intent":detached}

    @staticmethod
    def unpack_intent(payload):
        if not isinstance(payload,Mapping) or payload.get("version") != CANDIDATE_VERSION:
            raise ValueError("Incompatible typed-intent codec")
        return CandidateCodec.pack_intent(payload.get("intent"))["intent"]


def _features(action, parameters, own, target, now, cost):
    result = [float(action == name) for name in ACTION_NAMES]
    origin = _xy(own)
    location = None
    if parameters.get("path"):
        location = _xy(parameters["path"][-1])
    elif parameters.get("center"):
        location = _xy(parameters["center"])
    elif parameters.get("payload", {}).get("position"):
        location = _xy(parameters["payload"]["position"])
    elif target is not None:
        location = _nearest(origin, target) if "visible_segments" in target else _xy(target) if "x" in target else None
    dx, dy = (location[0]-origin[0], location[1]-origin[1]) if location else (0., 0.)
    payload = parameters.get("payload", {})
    values = [number(parameters.get("duration"))/10, cost/100, dx/100, dy/100,
              math.hypot(dx,dy)/100, float(location is not None), number(parameters.get("quantity"))/100,
              number(parameters.get("length"))/8, float(parameters.get("orientation") == "x"),
              float(parameters.get("orientation") == "y"), max(0., now-number(payload.get("observed_at",now)))/1800,
              number(payload.get("quantity"))/100, float(target is not None),
              float(target is not None and target.get("type") == own.get("type")),
              number(target.get("life"))/100 if target else 0., number(target.get("stamina"))/100 if target else 0.]
    result.extend(max(-1., min(1., v)) for v in values)
    result.extend(float(parameters.get("resource", payload.get("resource")) == resource) for resource in RESOURCES)
    result.extend(float(parameters.get("kind") == kind) for kind in SIGNAL_KINDS)
    result.extend([float(target is not None and target.get("type") == kind) for kind in ("Human", "Zombie", "Gate", "Barricade")])
    result.append(float(any(abs(v) > 1 for v in values)))
    return tuple(result + [0.] * (CANDIDATE_DIM-len(result)))


def _spread(items):
    """Dyadic midpoint order covers numerical ranges before filling gaps."""
    if not items:
        return []
    result, intervals = [], [(0, len(items))]
    while intervals:
        following = []
        for low, high in intervals:
            if low >= high:
                continue
            middle = (low+high)//2
            result.append(items[middle])
            following.extend(((low,middle), (middle+1,high)))
        intervals = following
    return result


def _balanced(items):
    groups = defaultdict(list)
    for candidate in items:
        groups[candidate.stratum].append(candidate)
    groups = [_spread(sorted(group, key=lambda c: (c.features, json.dumps(c.intent.to_record(), sort_keys=True))))
              for _, group in sorted(groups.items())]
    return [group[i] for i in range(max(map(len, groups), default=0)) for group in groups if i < len(group)]


class NeutralCandidateGenerator:
    version = CANDIDATE_VERSION

    def __init__(self, cap=128, *, candidate_limit=None):
        self.cap = int(cap if candidate_limit is None else candidate_limit)
        if self.cap < 1:
            raise ValueError("Candidate cap must be positive")

    def generate(self, observation, memory=None, rng=None):
        observation = record(observation)
        own = observation["self_state"]
        now = number(observation.get("time", 0))
        origin = _xy(own)
        properties = {**profile(own, observation.get("time", "0")), **own}
        allowed = set(capabilities(own))
        allowed = {name for name in allowed if number(own.get("cooldowns", {}).get(name, 0)) <= now
                   and number(own.get("stamina", 0)) >= number(ACTIONS[name]["stamina_cost"])}
        environment = observation.get("local_environment", {})
        agents = rows(observation.get("local_agents", {}))
        barriers = rows(environment.get("barriers", {}))
        stocks, remains = rows(environment.get("stockpiles", {})), rows(environment.get("remains", {}))
        visible_segments = [segment for barrier in barriers if blocking(barrier) for segment in _segments(barrier)]
        width = number(observation.get("world", {}).get("length", 1000))
        height = number(observation.get("world", {}).get("width", 1000))
        available = {r: max(0, int(own.get("inventory", {}).get(r, 0)-own.get("reserved", {}).get(r, 0))) for r in RESOURCES}
        proposed = {}

        def add(action, target=None, parameters=None, stratum=""):
            if action not in allowed:
                return
            parameters = record(parameters or {})
            default_duration = properties.get("treatment_duration") if action == "treat_infection" else properties.get("dash_duration") if action == "dash" else None
            parameters.setdefault("duration", default_duration or ACTIONS[action]["duration_min"])
            cost = number(ACTIONS[action]["stamina_cost"])
            if parameters.get("path"):
                cost += sum(math.dist(_xy(a), _xy(b)) for a,b in zip(parameters["path"], parameters["path"][1:]))*number(properties.get("movement_cost"))
            if cost > number(own.get("stamina", 0))+1e-9:
                return
            intent = ActionIntent(action, target.get("id") if target is not None else None, parameters)
            key = json.dumps(intent.to_record(), sort_keys=True, separators=(",", ":"), allow_nan=False)
            proposed.setdefault(key, Candidate(intent, _features(action, parameters, own, target, now, cost), True, stratum))

        for duration in (.5, 1., 3., 5.):
            add("wait", parameters={"duration": duration}, stratum=str(duration))
        for duration in (1., 3., 5.):
            add("rest", parameters={"duration": duration}, stratum=str(duration))

        def movement(destination, action, duration, stratum):
            distance = math.dist(origin, destination)
            speed = number(properties.get("base_speed", 0))*number(properties.get("dash_multiplier", 1.5)) if action == "dash" else number(properties.get("speed", 0))
            maximum = speed*duration
            if not distance or maximum <= 0:
                return
            fraction = min(1., maximum/distance)
            end = (max(0., min(width, origin[0]+fraction*(destination[0]-origin[0]))),
                   max(0., min(height, origin[1]+fraction*(destination[1]-origin[1]))))
            if math.dist(origin, end) < 1e-9 or _crosses(origin, end, visible_segments):
                return
            add(action, parameters={"duration": duration, "path": [dict(x=origin[0],y=origin[1],offset=0), dict(x=end[0],y=end[1],offset=duration)]}, stratum=stratum)

        for action in ("move", "dash"):
            if action not in allowed:
                continue
            durations = (.5, 1., 3.) if action == "move" else (number(properties.get("dash_duration",1)),)
            for duration in durations:
                for heading in range(16):
                    angle = heading*math.tau/16
                    movement((origin[0]+1000*math.cos(angle), origin[1]+1000*math.sin(angle)), action, duration, "heading:"+str(duration))
                goals = [(kind, _xy(obj)) for kind, group in (("agent",agents), ("stockpile",stocks), ("remains",remains)) for obj in group]
                for barrier in barriers:
                    near = _nearest(origin, barrier)
                    if near:
                        d = math.dist(origin, near)
                        if d > 1e-8:
                            goals.append(("barrier", (near[0]+(origin[0]-near[0])*1e-7/d, near[1]+(origin[1]-near[1])*1e-7/d)))
                for entry in (memory or {}).get("cache", ()):
                    value = entry.get("record", {})
                    if "x" in value:
                        goals.append(("remembered:"+entry.get("kind", "entity"), _xy(value)))
                for kind, destination in goals:
                    movement(destination, action, duration, kind+":"+str(duration))

        for action in ("melee", "power_strike", "claw", "bite", "spit", "first_aid", "treat_infection", "prophylaxis", "mark_target", "transfer"):
            if action not in allowed:
                continue
            reach = number(properties.get("spit_range",12)) if action == "spit" else ACTIONS[action].get("reach", math.inf)
            for target in [own]+agents:
                if number(target.get("life", 0)) <= 0 or math.dist(origin, _xy(target)) > reach:
                    continue
                self_target = str(target.get("id")) == str(own.get("id"))
                if action in ("melee", "power_strike", "claw", "bite", "spit"):
                    if self_target or target.get("type") == own.get("type"):
                        continue
                    if action == "spit" and number(own.get("spit_charges"))-number(own.get("reserved_charges")) < 1:
                        continue
                if action in ("first_aid", "treat_infection", "prophylaxis", "transfer"):
                    if target.get("type") != "Human":
                        continue
                    if action == "first_aid" and (number(target.get("life",100)) >= 100 or available["MEDICAL_SUPPLY"] < 1):
                        continue
                    if action == "treat_infection" and (not target.get("infection_episode") or available["MEDICAL_SUPPLY"] < number(properties.get("treatment_cost",1)) or number(target.get("conversion_due_at",now+1)) <= now):
                        continue
                    if action == "prophylaxis" and (target.get("infection_episode") or available["MEDICAL_SUPPLY"] < 1):
                        continue
                    if action == "transfer":
                        if self_target:
                            continue
                        capacity = int(number(target.get("carry_capacity",0))-sum(target.get("inventory",{}).values()))
                        for resource in RESOURCES:
                            maximum = min(available[resource], capacity)
                            for quantity in sorted({1, maximum} if maximum >= 1 else set()):
                                add(action, target, {"resource":resource,"quantity":quantity}, resource+":"+str(quantity == maximum))
                        continue
                add(action, target, stratum=target.get("type", "entity"))

        capacity = int(number(own.get("carry_capacity",0))-sum(own.get("inventory",{}).values()))
        for resource in RESOURCES:
            for quantity in sorted({1, available[resource]} if available[resource] >= 1 else set()):
                add("drop", parameters={"resource":resource,"quantity":quantity}, stratum=resource)
            for stock in stocks:
                if math.dist(origin, _xy(stock)) > ACTIONS["pickup"]["reach"]:
                    continue
                stock_available = stock.get("available",{}).get(resource, stock.get("inventory",{}).get(resource,0)-stock.get("reserved",{}).get(resource,0))
                maximum = min(int(stock_available), capacity)
                for quantity in sorted({1,maximum} if maximum >= 1 else set()):
                    add("pickup", stock, {"resource":resource,"quantity":quantity}, resource+":"+str(quantity == maximum))
        if available["FOOD"] >= 1 and number(own.get("hunger")) > 0:
            add("eat")
        if number(own.get("life",100)) < 100 or number(own.get("stamina",100)) < 100:
            for corpse in remains:
                if math.dist(origin, _xy(corpse)) <= ACTIONS["feed"]["reach"] and number(corpse.get("biomass"))-number(corpse.get("reserved_biomass")) >= 1:
                    add("feed", corpse)
        for barrier in barriers:
            near = _nearest(origin, barrier)
            if near is None or math.dist(origin, near) > 2:
                continue
            kind, mode = barrier.get("type"), barrier.get("mode")
            if kind == "Gate" and mode == "CLOSED":
                add("open_gate", barrier)
            if kind == "Gate" and mode == "OPEN":
                add("close_gate", barrier)
            if kind == "Gate" and mode == "CLOSED" or kind == "Barricade" and number(barrier.get("integrity")) > 0:
                add("smash", barrier); add("demolish", barrier)
            if kind in ("Gate","Barricade") and number(barrier.get("integrity")) < number(barrier.get("max_integrity")) and (kind == "Gate" or number(barrier.get("integrity")) > 0) and available["MATERIAL"] >= number(properties.get("repair_material_cost",1)):
                add("repair_barrier", barrier)
        for action in ("guard", "recon", "rally"):
            add(action)

        if "build_barricade" in allowed and available["MATERIAL"] >= number(properties.get("build_material_cost",2)):
            occupants = [own]+agents+stocks+remains
            for ix in range(-4,5):
                for iy in range(-4,5):
                    center = (origin[0]+ix*.5, origin[1]+iy*.5)
                    if math.dist(origin, center) > 2:
                        continue
                    for orientation in ("x","y"):
                        for length in (2,4,6,8):
                            dx,dy = (length/2,.5) if orientation == "x" else (.5,length/2)
                            footprint = (center[0]-dx,center[1]-dy,center[0]+dx,center[1]+dy)
                            if not (0 <= footprint[0] < footprint[2] <= width and 0 <= footprint[1] < footprint[3] <= height) or any(contains(footprint,obj) for obj in occupants):
                                continue
                            inner = (footprint[0]+1e-8,footprint[1]+1e-8,footprint[2]-1e-8,footprint[3]-1e-8)
                            corners = [(footprint[x],footprint[y]) for x in (0,2) for y in (1,3)]
                            if any(segment_intersects(a,b,inner) for a,b in visible_segments) or any(math.dist(origin,p) > number(properties.get("sense_r",0)) or _crosses(origin,p,visible_segments) for p in corners):
                                continue
                            add("build_barricade", parameters={"center":{"x":center[0],"y":center[1]}, "orientation":orientation,"length":length}, stratum=orientation+":"+str(length))

        facts = [(obj, observation.get("time","0")) for obj in [own]+agents+stocks+remains]
        # The existing engine can authenticate relayed reports while their
        # received signal remains live. Older indirect facts still guide moves.
        facts.extend((entry.get("record",{}), entry.get("observed_at","0")) for entry in (memory or {}).get("cache",())
                     if "x" in entry.get("record",{}) and (entry.get("provenance") != "signal" or
                         entry.get("report_expires_at") is not None and number(entry["report_expires_at"]) > now))
        for obj, observed_at in facts:
            if "x" not in obj or number(observed_at) > now:
                continue
            payload = {"position":{"x":number(obj["x"]),"y":number(obj["y"])}, "observed_at":str(observed_at)}
            if obj.get("id") is not None:
                payload["entity_id"] = str(obj["id"])
            if obj.get("type") in ("Human", "Zombie"):
                payload["type"] = obj["type"]
            for kind in ("WARNING","REQUEST_HELP","DIRECTION"):
                add("signal", parameters={"kind":kind,"payload":payload}, stratum=kind+":"+str(number(observed_at)==now))
            for resource, quantity in obj.get("inventory",{}).items():
                if resource in RESOURCES:
                    add("signal", parameters={"kind":"RESOURCE_REPORT", "payload":{**payload,"resource":resource,"quantity":int(quantity)}}, stratum="RESOURCE_REPORT:"+resource)
            if obj.get("resource") in RESOURCES and obj.get("quantity") is not None:
                add("signal", parameters={"kind":"RESOURCE_REPORT","payload":{**payload,"resource":obj["resource"],"quantity":int(obj["quantity"])}}, stratum="RESOURCE_REPORT:"+obj["resource"])
            add("scream", parameters={"payload":payload}, stratum=str(number(observed_at)==now))

        groups = defaultdict(list)
        for candidate in proposed.values():
            groups[candidate.intent.action].append(candidate)
        ordered = {action:_balanced(group) for action,group in groups.items()}
        kinds = sorted(ordered, key=lambda name:(name != "wait", name))
        retained = []
        for index in range(max((len(group) for group in ordered.values()), default=0)):
            for kind in kinds:
                if index < len(ordered[kind]) and len(retained) < self.cap:
                    retained.append(ordered[kind][index])
            if len(retained) >= self.cap:
                break
        if not retained:
            # The coordinator only requests living idle agents; keep the codec
            # total for diagnostic observations without consulting hidden state.
            parameters = {"duration":.5}
            retained = [Candidate(ActionIntent("wait", parameters=parameters), _features("wait",parameters,own,None,now,0))]
        offered_counts = dict(Counter(c.intent.action for c in proposed.values()))
        retained_counts = dict(Counter(c.intent.action for c in retained))
        kept = {json.dumps(c.intent.to_record(),sort_keys=True) for c in retained}
        omitted_targets = sorted({str(c.intent.target) for c in proposed.values() if c.intent.target is not None and json.dumps(c.intent.to_record(),sort_keys=True) not in kept})
        offered_pairs = {(c.intent.action,str(c.intent.target)) for c in proposed.values() if c.intent.target is not None}
        retained_pairs = {(c.intent.action,str(c.intent.target)) for c in retained if c.intent.target is not None}
        audit = {"version":self.version,"cap":self.cap,"offered":len(proposed),"retained":len(retained),
                 "truncated":len(proposed)>self.cap,"offered_by_action":offered_counts,"retained_by_action":retained_counts,
                 "omitted_target_ids":omitted_targets,"dropped_action_targets":[list(pair) for pair in sorted(offered_pairs-retained_pairs)],
                 "restrictions":{"headings":16,"move_durations":[.5,1,3],
                 "wait_durations":[.5,1,3,5],"rest_durations":[1,3,5],"quantities":"one-or-local-maximum",
                 "construction_grid":.5,"construction_lengths":[2,4,6,8],"routing":"observed-surface straight segments"}}
        return CandidateSet(tuple(retained),audit)


def generate_candidates(observation, memory=None, rng=None, *, cap=128):
    return NeutralCandidateGenerator(cap).generate(observation,memory,rng)
