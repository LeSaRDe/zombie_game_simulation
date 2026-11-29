"""Frozen-policy evaluation with retained failures, histories and artifact pins."""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path
import time

from ._io import digest, file_digest, read_json, write_json
from .config import MARLConfig


def policy_from_spec(spec, species):
    from ..policies import create_model
    if isinstance(spec, dict):
        parameters = spec.get("parameters", {})
        name = spec.get("model_id")
        artifact = spec.get("artifact")
    else:
        parameters, name, artifact = {}, str(spec), None
    if artifact:
        from .model import MARLModel
        model = MARLModel.load(artifact, parameters=parameters)
    elif name == "neutral_random":
        from .baselines import NeutralRandomModel
        model = NeutralRandomModel(parameters)
    elif name == "neutral_utility":
        from .baselines import NeutralUtilityModel
        model = NeutralUtilityModel(parameters)
    else:
        model = create_model(name or species + "DefaultModel", parameters)
    if species not in model.applicable_types:
        raise ValueError("Evaluation policy has incompatible species")
    return model


def evaluate(cases, policies, output, *, settings=None, split="development", selection=None, opponent="fixed"):
    """Evaluate the complete declared case list once, recording every failure.

    Sealed scenarios must come from ScenarioSplits.load with a verified selection.
    This entry point additionally pins the chosen actors to that selection.
    """
    from .collector import collect_episode
    if split not in {"development", "validation", "test"}:
        raise ValueError("Evaluation cannot access training partitions")
    settings = MARLConfig.from_dict(settings or {})
    models = {species: policy_from_spec(policies.get(species, species + "DefaultModel"), species) for species in ("Human", "Zombie")}
    pins = {species: model.manifest() for species, model in models.items()}
    if split == "test":
        if selection is None:
            raise ValueError("Test evaluation requires a frozen selection")
        selection = read_json(selection) if isinstance(selection, (str, Path)) else selection
        if selection.get("sha256") != digest({k: v for k, v in selection.items() if k != "sha256"}) or selection.get("selection_split") != "validation":
            raise ValueError("Invalid selection receipt")
        for species, artifact_pin in selection["artifacts"].items():
            supplied = policies.get(species)
            if not isinstance(supplied, dict) or not supplied.get("artifact") or file_digest(Path(supplied["artifact"]) / "manifest.json") != artifact_pin:
                raise ValueError("Test actor differs from validation-selected artifact")
            selected_manifest = selection.get("model_manifests", {}).get(species)
            if selected_manifest is None or _inference_variant(selected_manifest) != _inference_variant(pins[species]):
                raise ValueError("Test inference settings differ from the validation-selected policy")
    cases = list(cases)
    if not cases or len({c["instance_id"] for c in cases}) != len(cases):
        raise ValueError("Evaluation requires distinct declared cases")
    if any(c.get("split", split) != split for c in cases):
        raise ValueError("Case split differs from requested evaluation scope")
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {"schema": "zombie-sim/marl-evaluation-v1", "split": split, "status": "RUNNING",
              "policy_manifests": pins, "selection": selection, "opponent": opponent, "rows": [],
              "settings": settings.to_dict(), "expected_cases": len(cases), "started_unix": time.time()}
    write_json(output / "report.json", report)
    for index, case in enumerate(cases):
        row = {"scenario_id": case["instance_id"], "family": case.get("family", "declared"),
               "scenario_seed": case["scenario"]["seed"], "split": split, "opponent": opponent}
        try:
            rollout = collect_episode(deepcopy(case["scenario"]), {}, output_dir=output / f"episode-{index:05d}",
                                      seed=case["scenario"]["seed"], settings=settings, opponents=models,
                                      metadata={k: v for k, v in row.items()})
            row.update(status="PASS", metrics=rollout.metrics, history_path=rollout.history_path,
                       rollout_path=rollout.path)
            from ..storage import History
            from .emergence import interaction_metrics
            history=History(rollout.history_path,read_only=True)
            try:row['interactions']=interaction_metrics(history.events(),history.state_at().get('occurrences',{}))
            finally:history.close()
            with rollout.open() as store:
                controllers=[{'agent':r[0],'species':r[1],'start':r[2],'end':r[3],'reason':r[4]} for r in store.rows('SELECT agent,species,start,end,reason FROM controllers')]
            row['controller_lifetimes']=controller_metrics(controllers,rollout.metrics['horizon'])
            from .resources import run_scope
            row['scope']=run_scope(rollout.metrics['n0'],rollout.metrics['simulated_seconds'],rollout.metrics['horizon'],terminal_reason='NO_LIVING_AGENTS' if not sum(rollout.metrics['final_counts'][k] for k in ['humans','zombies']) else 'HORIZON',final_population=sum(rollout.metrics['final_counts'][k] for k in ['humans','zombies']),history_complete=True)
        except Exception as error:
            row.update(status="FAIL", error={"type": type(error).__name__, "message": str(error)})
        report["rows"].append(row)
        write_json(output / "report.json", report)
    report["status"] = "PASS" if all(row["status"] == "PASS" for row in report["rows"]) else "FAIL"
    report["completion"]=completion_summary(report["rows"],[c["scenario"]["seed"] for c in cases],primary=["C_H","C_Z"],exploratory=["groups"])
    report["distribution"]=distribution_labels([], [c["instance_id"] for c in cases])
    report["wall_seconds"] = time.time() - report["started_unix"]
    report["outcomes_sha256"] = digest(report["rows"])
    write_json(output / "report.json", report)
    return report


def verify_report(report):
    if report.get("outcomes_sha256") != digest(report["rows"]):
        raise ValueError("Evaluation outcomes changed after analysis")
    if report.get("status") != "PASS" or len(report["rows"]) != report["expected_cases"] or not report["rows"] or any(row.get("status") != "PASS" for row in report["rows"]):
        raise ValueError("Incomplete or failed evaluations cannot qualify a policy")
    return report


def _inference_variant(manifest):
    from .encoding import CAPS
    parameters = manifest.get("parameters", {})
    ablations = parameters.get("ablations", {})
    return {"species": manifest.get("species"), "tensor_checksum": manifest.get("tensor_checksum"),
            "candidate_limit": parameters.get("candidate_limit", 128),
            "encoder_caps": {**CAPS, **parameters.get("encoder_caps", {})},
            "channels": {name: not (ablations.get("no_" + name, False) or ablations.get(name, True) is False)
                         for name in ("signals", "memory", "roles")}, "device": parameters.get("device", "cpu")}


def aggregate(report, species, opponent_weights=None):
    """Equal family weights, then declared opponent weights inside each family."""
    verify_report(report)
    weights = opponent_weights or {report.get("opponent", "fixed"): 1.}
    if not weights or any(not math.isfinite(w) or w < 0 for w in weights.values()) or abs(sum(weights.values()) - 1) > 1e-9:
        raise ValueError("Opponent weights must be nonnegative and sum to one")
    cells = {}
    for row in report["rows"]:
        if row["opponent"] not in weights:
            raise ValueError("Unexpected opponent cell")
        metrics = row["metrics"][species]
        count = metrics["initial_controllers"]
        survival = metrics["initial_individual_survival_seconds"] / (count * row["metrics"]["horizon"]) if count else None
        if survival is None:
            raise ValueError("The initial-identity survival guard needs at least one initial member")
        if not math.isfinite(metrics["cohort_score"]) or not math.isfinite(survival):
            raise ValueError("Outcome measures must be finite")
        cells.setdefault((row["family"], row["opponent"]), []).append((metrics["cohort_score"], survival))
    families = sorted({key[0] for key in cells})
    values = []
    for family in families:
        if any((family, opponent) not in cells for opponent in weights):
            raise ValueError("Missing declared family/opponent cell")
        values.append([sum(weights[o] * sum(v[i] for v in cells[family, o]) / len(cells[family, o]) for o in weights) for i in (0, 1)])
    return {"cohort_score": sum(x[0] for x in values) / len(values),
            "initial_survival_fraction": sum(x[1] for x in values) / len(values),
            "family_weights": {f: 1 / len(families) for f in families}, "opponent_weights": weights}


def cross_play(cases, human_policies, zombie_policies, output, **options):
    """Every row/column pair gets the same declared worlds; no winner filtering."""
    output = Path(output)
    cases = list(cases)
    if not human_policies or not zombie_policies:
        raise ValueError("Cross-play requires both nonempty policy sets")
    output.mkdir(parents=True, exist_ok=False)
    cells = []
    for i, (human_name, human) in enumerate(sorted(human_policies.items())):
        for j, (zombie_name, zombie) in enumerate(sorted(zombie_policies.items())):
            report = evaluate(cases, {"Human": human, "Zombie": zombie}, output / f"cell-{i}-{j}", **options)
            cells.append({"Human": human_name, "Zombie": zombie_name, "status": report["status"],
                          "scores": {s: aggregate(report, s) for s in ("Human", "Zombie")} if report["status"] == "PASS" else None})
            write_json(output / "cross-play.json", {"cells": cells, "complete": False})
    result = {"cells": cells, "complete": True, "status": "PASS" if all(c["status"] == "PASS" for c in cells) else "FAIL"}
    if len(human_policies)==len(zombie_policies) and result['status']=='PASS':
        hs,zs=sorted(human_policies),sorted(zombie_policies)
        matrix=[[next(c['scores']['Human']['cohort_score']-c['scores']['Zombie']['cohort_score'] for c in cells if c['Human']==h and c['Zombie']==z) for z in zs] for h in hs]
        result['matrix_summary']=crossplay_summary(matrix,hs)
    write_json(output / "cross-play.json", result)
    return result


def completion_summary(rows, required_seeds, *, primary=(), exploratory=()):
    """Retain failed and absent experimental units without survivor filtering."""
    seen={r.get('scenario_seed',r.get('seed')) for r in rows}
    failed=sorted(r.get('scenario_seed',r.get('seed')) for r in rows if r.get('status') not in ('PASS','complete'))
    missing=sorted(set(required_seeds)-seen)
    return {'missing_seeds':missing,'failed_seeds':failed,'qualified':not missing and not failed and bool(rows),
            'confirmatory_metrics':list(primary),'exploratory_metrics':list(exploratory)}


def crossplay_summary(scores, labels):
    if len(scores)!=len(labels) or any(len(row)!=len(labels) for row in scores):raise ValueError('Incomplete cross-play matrix shape')
    missing=[[i,j] for i,row in enumerate(scores) for j,v in enumerate(row) if v is None]
    if any(v is not None and not math.isfinite(v) for row in scores for v in row):raise ValueError('Nonfinite cross-play score')
    dominant=[] if missing else [label for i,label in enumerate(labels) if all(i==j or scores[i][j]>0 for j in range(len(labels)))]
    return {'matrix':deepcopy(scores),'dominant_policies':dominant,'missing_cells':missing}


def distribution_labels(train_layouts, test_layouts, *, scale=None, crowding=None):
    def density_equal(value):
        if not value:return None
        ratios=[n/a for n,a in zip(value['agents'],value['areas'])]
        return bool(ratios) and all(math.isclose(v,ratios[0]) for v in ratios)
    return {'unseen_layouts':sorted(set(test_layouts)-set(train_layouts)),'shared_layouts':sorted(set(test_layouts)&set(train_layouts)),
            'scale_density_equal':density_equal(scale),'crowding_density_equal':density_equal(crowding)}


def controller_metrics(controllers, horizon):
    """Separate species-controller time from persistent physical-identity time."""
    identities={}
    for row in controllers:
        r=identities.setdefault(row['agent'],{'human_survival':0.,'zombie_controller_survival':0.,'identity_survival':0.,'conversion_count':0,'death_count':0,'censored':False})
        elapsed=float(row['end'])-float(row['start'])
        if elapsed<0:raise ValueError('Negative controller lifetime')
        if row['species']=='Human':r['human_survival']+=elapsed
        elif row['species']=='Zombie':r['zombie_controller_survival']+=elapsed
        else:raise ValueError('Unknown controller species')
        r['identity_survival']+=elapsed
        r['conversion_count']+=row['reason']=='conversion';r['death_count']+=row['reason']=='death'
        r['censored']|=row['end']>=horizon and row['reason'] not in ('death','conversion')
    return identities
