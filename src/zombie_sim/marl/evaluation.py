"""Frozen-policy evaluation with retained failures, histories and artifact pins."""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path
import time

from ._io import digest, file_digest, read_json, write_json
from .config import MARLConfig


def _canonical_device(device):
    import torch
    parsed = torch.device(device)
    return "cuda:0" if parsed.type == "cuda" and parsed.index is None else str(parsed)


def execution_profile(settings):
    """Execution and outcome semantics that a sealed condition must preserve."""
    settings = MARLConfig.from_dict(settings)
    names = ("env_workers", "cpu_threads", "alpha", "eta", "q_human", "q_zombie", "beta", "tau")
    return {"device": _canonical_device(settings.device), **{name: getattr(settings, name) for name in names}}


def policy_from_spec(spec, species, *, device=None):
    from ..policies import create_model
    if isinstance(spec, dict):
        parameters = deepcopy(spec.get("parameters", {}))
        name = spec.get("model_id")
        artifact = spec.get("artifact")
    else:
        parameters, name, artifact = {}, str(spec), None
    neural = bool(artifact) or bool(name and name.startswith("marl"))
    if device is not None and neural:
        device = _canonical_device(device)
        if "device" in parameters and _canonical_device(parameters["device"]) != device:
            raise ValueError("Policy device conflicts with the evaluation execution profile")
        parameters["device"] = device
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


def policy_identity(manifest):
    """Bind effective behavior, independent of an actor's filesystem location."""
    if "tensor_checksum" not in manifest:
        return deepcopy(manifest)
    return {"kind": "marl", "variant": _inference_variant(manifest),
            **{name: deepcopy(manifest.get(name)) for name in (
                "model_id", "model_version", "artifact_manifest_sha256", "architecture",
                "dependencies", "normalization", "torch_version")}}


def _case_row(case, index, split, opponent):
    return {"case_index": index, "scenario_id": case["instance_id"],
            "family": case.get("family", "declared"), "scenario_seed": case["scenario"]["seed"],
            "split": split, "opponent": opponent}


def _evaluate_case(arguments):
    """Spawn entry point. Only JSON specifications cross the process boundary."""
    from .collector import collect_episode
    from .execution import configure_execution
    case, index = arguments["case"], arguments["index"]
    row = _case_row(case, index, arguments["split"], arguments["opponent"])
    directory = Path(arguments["output"]) / f"episode-{index:05d}"
    try:
        settings = MARLConfig.from_dict(arguments["settings"])
        settings.device = configure_execution(settings.device, settings.cpu_threads)
        models = {species: policy_from_spec(arguments["policies"].get(species, species + "DefaultModel"),
                                            species, device=settings.device)
                  for species in ("Human", "Zombie")}
        identities = {species: policy_identity(model.manifest()) for species, model in models.items()}
        if identities != arguments["policy_identities"]:
            raise ValueError("Worker policy differs from the frozen evaluation policy")
        row["policy_identity_sha256"] = digest(identities)
        rollout = collect_episode(deepcopy(case["scenario"]), {}, output_dir=directory,
                                  seed=case["scenario"]["seed"], settings=settings, opponents=models,
                                  metadata=deepcopy(row))
        row.update(status="PASS", metrics=rollout.metrics, history_path=rollout.history_path,
                   rollout_path=rollout.path)
        from ..storage import History
        from .emergence import interaction_metrics
        history = History(rollout.history_path, read_only=True)
        try:
            row["interactions"] = interaction_metrics(history.events(), history.state_at().get("occurrences", {}))
        finally:
            history.close()
        with rollout.open() as store:
            controllers = [{"agent": r[0], "species": r[1], "start": r[2], "end": r[3], "reason": r[4]}
                           for r in store.rows("SELECT agent,species,start,end,reason FROM controllers")]
        row["controller_lifetimes"] = controller_metrics(controllers, rollout.metrics["horizon"])
        from .resources import run_scope
        living = sum(rollout.metrics["final_counts"][key] for key in ("humans", "zombies"))
        row["scope"] = run_scope(rollout.metrics["n0"], rollout.metrics["simulated_seconds"],
                                 rollout.metrics["horizon"],
                                 terminal_reason="HORIZON" if living else "NO_LIVING_AGENTS",
                                 final_population=living, history_complete=True)
    except Exception as error:
        row.update(status="FAIL", error={"type": type(error).__name__, "message": str(error)})
    directory.mkdir(parents=True, exist_ok=True)
    write_json(directory / "evaluation.json", row)
    return row


def _verify_condition(selection, cases, pins, settings, opponent):
    """A v2 receipt binds the complete condition and authorized test partition."""
    from .experiments import ScenarioSplits
    condition = selection["condition"]
    identities = {species: policy_identity(manifest) for species, manifest in pins.items()}
    if identities != condition["policy_identities"]:
        raise ValueError("Test policy or opponent differs from the validation condition")
    if opponent != condition["opponent"]:
        raise ValueError("Test opponent condition label differs from validation")
    if execution_profile(settings) != condition["execution_profile"]:
        raise ValueError("Test execution profile differs from validation")
    splits = ScenarioSplits(selection["split_manifest_path"])
    if splits.sha256 != selection["split_manifest_sha256"]:
        raise ValueError("Selected split manifest changed")
    expected = splits.load("test", selection, purpose="evaluation")
    if digest(cases) != digest(expected):
        raise ValueError("Test cases differ from the complete declared sealed partition")


def evaluate(cases, policies, output, *, settings=None, split="development", selection=None, opponent="fixed"):
    """Evaluate every declared case, retaining failures and stable input order.

    CUDA execution is explicit and verified by the collector. Parallel workers
    own independent worlds and reload immutable policy specifications.
    """
    from .execution import configure_execution
    if split not in {"development", "validation", "test"}:
        raise ValueError("Evaluation cannot access training partitions")
    if set(policies) - {"Human", "Zombie"}:
        raise ValueError("Evaluation policy keys must be Human or Zombie")
    settings = MARLConfig.from_dict(settings or {})
    settings.device = configure_execution(settings.device, settings.cpu_threads)
    cases = list(cases)
    if not cases or len({case["instance_id"] for case in cases}) != len(cases):
        raise ValueError("Evaluation requires distinct declared cases")
    if any(case.get("split", split) != split for case in cases):
        raise ValueError("Case split differs from requested evaluation scope")
    models = {species: policy_from_spec(policies.get(species, species + "DefaultModel"), species,
                                        device=settings.device) for species in ("Human", "Zombie")}
    pins = {species: model.manifest() for species, model in models.items()}
    if split == "test":
        if selection is None:
            raise ValueError("Test evaluation requires a frozen selection")
        from .tuning import verify_selection
        selection = verify_selection(selection)
        for species, artifact_pin in selection["artifacts"].items():
            supplied = policies.get(species)
            if not isinstance(supplied, dict) or not supplied.get("artifact") or file_digest(Path(supplied["artifact"]) / "manifest.json") != artifact_pin:
                raise ValueError("Test actor differs from validation-selected artifact")
            selected_manifest = selection.get("model_manifests", {}).get(species)
            if selected_manifest is None or _inference_variant(selected_manifest) != _inference_variant(pins[species]):
                raise ValueError("Test inference settings differ from the validation-selected policy")
        if selection.get("schema") == "zombie-sim/selected-marl-v2":
            _verify_condition(selection, cases, pins, settings, opponent)
    identities = {species: policy_identity(manifest) for species, manifest in pins.items()}
    del models
    if settings.device.startswith("cuda"):
        import torch
        torch.cuda.empty_cache()
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {"schema": "zombie-sim/marl-evaluation-v1", "split": split, "status": "RUNNING",
              "policy_manifests": pins, "selection": selection, "opponent": opponent, "rows": [],
              "settings": settings.to_dict(), "execution_profile": execution_profile(settings),
              "expected_cases": len(cases), "started_unix": time.time()}
    write_json(output / "report.json", report)
    tasks = [{"case": case, "index": index, "split": split, "opponent": opponent,
              "output": str(output), "settings": settings.to_dict(), "policies": deepcopy(policies),
              "policy_identities": identities} for index, case in enumerate(cases)]
    completed = {}

    def retain(index, row):
        completed[index] = row
        report["rows"] = [completed[key] for key in sorted(completed)]
        write_json(output / "report.json", report)

    if settings.env_workers == 1:
        for task in tasks:
            retain(task["index"], _evaluate_case(task))
    else:
        from concurrent.futures import ProcessPoolExecutor, as_completed
        import multiprocessing
        with ProcessPoolExecutor(max_workers=settings.env_workers,
                                 mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = {}
            for task in tasks:
                try:
                    futures[pool.submit(_evaluate_case, task)] = task
                except Exception as error:
                    row = _case_row(task["case"], task["index"], split, opponent)
                    row.update(status="FAIL", error={"type": type(error).__name__, "message": str(error)})
                    retain(task["index"], row)
            for future in as_completed(futures):
                task = futures[future]
                try:
                    row = future.result()
                except Exception as error:
                    row = _case_row(task["case"], task["index"], split, opponent)
                    row.update(status="FAIL", error={"type": type(error).__name__, "message": str(error)})
                retain(task["index"], row)
    report["status"] = "PASS" if len(completed) == len(cases) and all(row["status"] == "PASS" for row in report["rows"]) else "FAIL"
    report["completion"] = completion_summary(report["rows"], [case["scenario"]["seed"] for case in cases],
                                               primary=["C_H", "C_Z"], exploratory=["groups"])
    report["distribution"] = distribution_labels([], [case["instance_id"] for case in cases])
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
