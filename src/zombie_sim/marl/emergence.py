"""Descriptive grouping measurements; these never contribute training rewards."""
from __future__ import annotations

from collections import Counter, defaultdict
import math
import random


def _position(agent):
    p = agent.get("position", agent)
    return (float(p["x"]), float(p["y"])) if isinstance(p, dict) else tuple(map(float, p))


def components(agents, radius=10., minimum_size=3):
    if radius <= 0 or minimum_size < 1:
        raise ValueError("Positive radius and component size required")
    records = list(agents.values()) if isinstance(agents, dict) else list(agents)
    living = {str(a["id"]): a for a in records if a.get("life", 0) > 0}
    buckets, adjacency = defaultdict(list), {key: set() for key in living}
    for key, a in living.items():
        x, y = _position(a)
        cell = (a["type"], math.floor(x / radius), math.floor(y / radius))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for other in buckets[(cell[0], cell[1] + dx, cell[2] + dy)]:
                    u, v = _position(living[other])
                    if (x - u) ** 2 + (y - v) ** 2 <= radius ** 2:
                        adjacency[key].add(other)
                        adjacency[other].add(key)
        buckets[cell].append(key)
    seen, result = set(), []
    for key in sorted(living):
        if key in seen:
            continue
        pending, members = [key], set()
        while pending:
            member = pending.pop()
            if member in seen:
                continue
            seen.add(member)
            members.add(member)
            pending.extend(adjacency[member] - seen)
        if len(members) >= minimum_size:
            counts = Counter(living[x].get("role") or "NONE" for x in members)
            entropy = -sum((n / len(members)) * math.log2(n / len(members)) for n in counts.values())
            result.append({"species": living[key]["type"], "members": sorted(members),
                           "role_counts": dict(counts), "role_entropy_bits": entropy})
    return result


def persistent_groups(samples, radius=10., minimum_size=3, minimum_duration=10., overlap=.5, sample_interval=1.):
    """Match consecutive samples by Jaccard overlap, with deterministic ties.

    Duration is last_seen-first_seen: samples at 0 through 10 span ten seconds.
    Split/merge annotations describe overlap; only a one-to-one match continues
    a track. A sampling gap closes tracks rather than inventing persistence.
    """
    if not 0 < overlap <= 1 or minimum_duration < 0 or sample_interval <= 0:
        raise ValueError("Invalid group persistence settings")
    tracks, active, events = [], [], []
    last_time = None
    for sample in samples:
        time = float(sample["time"])
        if last_time is not None and time <= last_time:
            raise ValueError("Group samples must have strictly increasing timestamps")
        current = components(sample["agents"], radius, minimum_size)
        if last_time is not None and not math.isclose(time - last_time, sample_interval, abs_tol=1e-9):
            active = []
        edges, overlaps = [], []
        for old_id in active:
            previous = tracks[old_id]
            left = set(previous["members"])
            for new_id, group in enumerate(current):
                if previous["species"] != group["species"]:
                    continue
                right = set(group["members"])
                intersection = len(left & right)
                if intersection:
                    overlaps.append((old_id, new_id))
                score = intersection / len(left | right)
                if score >= overlap:
                    edges.append((-score, old_id, tuple(group["members"]), new_id))
        for old_id in active:
            children = [j for i, j in overlaps if i == old_id]
            if len(children) > 1:
                events.append({"kind": "split", "time": time, "track": old_id, "components": children})
        for new_id in range(len(current)):
            parents = [i for i, j in overlaps if j == new_id]
            if len(parents) > 1:
                events.append({"kind": "merge", "time": time, "tracks": parents, "component": new_id})
        used_old, used_new, next_active = set(), set(), []
        for _, old_id, _, new_id in sorted(edges):
            if old_id in used_old or new_id in used_new:
                continue
            used_old.add(old_id)
            used_new.add(new_id)
            track = tracks[old_id]
            track.update(current[new_id], last_seen=time, duration=time - track["first_seen"])
            track["samples"] += 1
            track["entropy_sum"] += current[new_id]["role_entropy_bits"]
            next_active.append(old_id)
        for new_id, group in enumerate(current):
            if new_id not in used_new:
                track_id = len(tracks)
                tracks.append({**group, "track_id": track_id, "first_seen": time, "last_seen": time,
                               "duration": 0., "samples": 1, "entropy_sum": group["role_entropy_bits"]})
                next_active.append(track_id)
        active, last_time = next_active, time
    for track in tracks:
        track["mean_role_entropy_bits"] = track.pop("entropy_sum") / track["samples"]
    return {"groups": [g for g in tracks if g["duration"] >= minimum_duration], "all_tracks": tracks,
            "split_merge_events": events, "settings": {"radius": radius, "minimum_size": minimum_size,
            "minimum_duration": minimum_duration, "jaccard": overlap, "sample_interval": sample_interval},
            "interpretation": "Spatial persistence is descriptive; it does not establish useful cooperation."}


def role_permutation(agents, seed=0, cell_size=10.):
    """Descriptive null: exchange labels only within species and spatial cells.

    Positions, environment, abundance and mechanics are unchanged. The returned
    labels must never be substituted into an engine as a physical intervention.
    """
    from copy import deepcopy
    rows = deepcopy(list(agents))
    cells = defaultdict(list)
    for index, agent in enumerate(rows):
        x, y = _position(agent)
        cells[(agent["type"], math.floor(x / cell_size), math.floor(y / cell_size))].append(index)
    rng = random.Random(seed)
    for key in sorted(cells):
        indices = sorted(cells[key], key=lambda i: str(rows[i]["id"]))
        roles = [rows[i].get("role") for i in indices]
        rng.shuffle(roles)
        for index, role in zip(indices, roles):
            rows[index]["role"] = role
    return {"agents": rows, "kind": "descriptive_role_label_permutation", "seed": seed, "cell_size": cell_size}


def interaction_summary(events):
    """Report attempted and completed outcomes separately, preserving event kinds."""
    counts = Counter()
    for event in events:
        action = event.get("action", event.get("name"))
        if action in {"transfer", "treat_infection", "first_aid", "repair_barrier", "rally", "signal", "mark_target", "scream"}:
            counts[(action, event.get("kind", "unknown"), str(event.get("outcome", "unspecified")))] += 1
    return [{"action": a, "event_kind": k, "outcome": o, "count": n} for (a, k, o), n in sorted(counts.items())]


def interaction_metrics(events, occurrences=None):
    """Count realized effects, separately from rejected/failed action attempts."""
    events=list(events);occurrences=occurrences or {}
    realized={e.get('kind') for e in events if e.get('result',e.get('outcome')) in (None,'SUCCEEDED')}
    result={'cures':0,'actual_healing':0.,'successful_transfers':0,'successful_rallies':0,'rejected_intents':0}
    for event in events:
        kind=event.get('kind');action=event.get('action',event.get('name',kind))
        outcome=event.get('result',event.get('outcome'))
        if kind=='intent_rejected' or outcome=='REJECTED':result['rejected_intents']+=1
        if outcome is not None and outcome!='SUCCEEDED':continue
        if kind=='cure' or (action=='treat_infection' and 'cure' not in realized):result['cures']+=1
        if kind=='healing' or (action=='first_aid' and 'healing' not in realized):
            occurrence=occurrences.get(event.get('occurrence',event.get('action_id')), {})
            result['actual_healing']+=float(event.get('actual_healing',event.get('amount',occurrence.get('healing',0))))
        if kind=='inventory_transfer' or (action=='transfer' and 'inventory_transfer' not in realized):result['successful_transfers']+=1
        if action=='rally':result['successful_rallies']+=1
    return result


def cooperation_assessment(*, persistent_groups=0, successful_help=0, controlled_gain=0., effect_interval=None,
                           complete=True, required_cells=0, observed_cells=0):
    """Separate spatial observations, procedural completeness and causal evidence."""
    procedure='PASS' if complete and observed_cells>=required_cells else 'FAIL'
    if procedure!='PASS':hypothesis='NOT_EVALUABLE'
    elif effect_interval is None or effect_interval[0]<=0<=effect_interval[1]:hypothesis='INCONCLUSIVE'
    elif effect_interval[0]>0 and successful_help>0 and controlled_gain>0:hypothesis='SUPPORTED'
    else:hypothesis='NOT_SUPPORTED'
    return {'procedure':procedure,'hypothesis':hypothesis,'proximity_evidence':persistent_groups>0,
            'functional_cooperation':'SUPPORTED' if hypothesis=='SUPPORTED' else 'NOT_SUPPORTED'}
