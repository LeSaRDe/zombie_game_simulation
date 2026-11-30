"""Command-line entry points for explicit Task 3 experiments."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import tomllib

from ._io import read_json, write_json
from .config import MARLConfig


def _recipe(path):
    from ..config import resolve_config
    path = Path(path).resolve()
    document = tomllib.loads(path.read_text()) if path.suffix == ".toml" else read_json(path)
    if "marl" not in document:
        return resolve_config(document), MARLConfig(), None
    scenario = document.get("scenario", {})
    if isinstance(scenario, str):
        scenario = resolve_config(path.parent / scenario)
    else:
        scenario = resolve_config(scenario)
    splits = str((path.parent / document["splits"]).resolve()) if document.get("splits") else None
    return scenario, MARLConfig.from_dict(document["marl"]), splits


def main(argv=None):
    parser = argparse.ArgumentParser(prog="zombie-sim marl", description="CPU-first recurrent Human/Zombie learning and evaluation")
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare", help="Create distinct train/validation/sealed task instances")
    prepare.add_argument("--output", required=True)
    prepare.add_argument("--stage", type=int, choices=range(4), default=0)
    prepare.add_argument("--train-count", type=int, default=10)
    prepare.add_argument("--validation-count", type=int, default=20)
    prepare.add_argument("--test-count", type=int, default=30)
    training = commands.add_parser("train", help="Train, or continue from a completed-update checkpoint")
    training.add_argument("recipe")
    training.add_argument("--output", required=True)
    training.add_argument("--resume")
    training.add_argument("--decisions", type=int)
    training.add_argument("--env-workers", type=int)
    training.add_argument("--device")
    training.add_argument("--install", action="store_true", help="Install exported actors in the local model picker")
    install = commands.add_parser("install", help="Validate and register one immutable actor artifact")
    install.add_argument("artifact")
    install.add_argument("--label")
    inspect = commands.add_parser("inspect", help="Show an actor manifest and validate its tensors")
    inspect.add_argument("artifact")
    evaluation = commands.add_parser("evaluate", help="Evaluate frozen actors; retain each world and failure")
    evaluation.add_argument("--human")
    evaluation.add_argument("--zombie")
    evaluation.add_argument("--scenario")
    evaluation.add_argument("--seeds", default="40000,40001,40002")
    evaluation.add_argument("--splits")
    evaluation.add_argument("--partition", choices=("validation", "test"), default="validation")
    evaluation.add_argument("--selection")
    evaluation.add_argument("--output", required=True)
    evaluation.add_argument("--device", help="Neural inference device; defaults to CPU or the frozen selection profile")
    evaluation.add_argument("--env-workers", type=int, help="Independent spawned evaluation worlds")
    evaluation.add_argument("--cpu-threads", type=int, help="Tensor-library threads per worker")
    evaluation.add_argument("--opponent", help="Declared condition label; defaults to the frozen selection label")
    evaluation.add_argument("--no-signals", action="store_true")
    evaluation.add_argument("--no-memory", action="store_true")
    tuning = commands.add_parser("tune", help="Run a preregistered bounded grid or one fixed configuration")
    tuning.add_argument("recipe")
    tuning.add_argument("--splits", required=True)
    tuning.add_argument("--output", required=True)
    tuning.add_argument("--decisions", type=int, required=True, help="Total learning decisions per trial plus whole-world overshoot")
    tuning.add_argument("--training-seeds", required=True)
    tuning.add_argument("--fixed", action="store_true")
    tuning.add_argument("--resume", action="store_true")
    tuning.add_argument("--total-budget", type=int)
    grouping = commands.add_parser("groups", help="Measure persistent groups in a retained simulation history")
    grouping.add_argument("history")
    grouping.add_argument("--output", required=True)
    grouping.add_argument("--radius", type=float, default=10)
    grouping.add_argument("--duration", type=float, default=10)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        from .experiments import prepare_splits
        result = prepare_splits(args.output, args.stage, args.train_count, args.validation_count, args.test_count)
    elif args.command == "train":
        from .trainer import train
        scenario, settings, splits_path = _recipe(args.recipe)
        options = settings.to_dict()
        for name in ("decisions", "env_workers", "device"):
            if getattr(args, name) is not None:
                options[name] = getattr(args, name)
        if splits_path:
            from .experiments import ScenarioSplits
            splits = ScenarioSplits(splits_path)
            cases = splits.load("train", purpose="training")
            options["scenarios"] = [{**c["scenario"], "family": c["family"], "stage": c["stage"], "split": "train"} for c in cases]
            for key, split in (("train_seeds", "train"), ("validation_seeds", "validation"), ("evaluation_seeds", "test")):
                options[key] = splits.manifest["partitions"][split]["seeds"]
        from .resources import preflight
        ready=preflight(options["device"])
        if ready["status"]!="READY":raise RuntimeError(str(ready))
        result = train(scenario, args.output, options, resume=args.resume)
        if args.install:
            from .registration import install_artifact
            result["installed"] = {s: install_artifact(p) for s, p in result["artifacts"].items()}
    elif args.command == "install":
        from .registration import install_artifact
        result = install_artifact(args.artifact, args.label)
    elif args.command == "inspect":
        from .model import MARLModel
        result = MARLModel.load(args.artifact).manifest()
    elif args.command == "evaluate":
        from .evaluation import evaluate
        from .experiments import ScenarioSplits, layout_identity
        if bool(args.splits) == bool(args.scenario):
            raise ValueError("Choose exactly one of --splits or --scenario")
        if args.splits:
            cases = ScenarioSplits(args.splits).load(args.partition, args.selection, purpose="evaluation")
            split = args.partition
        else:
            from ..config import resolve_config
            scenario = resolve_config(args.scenario)
            cases, split = [], "development"
            for seed in map(int, args.seeds.split(",")):
                cases.append({"instance_id": layout_identity(scenario) + f":seed-{seed}", "family": "development",
                              "split": split, "scenario": {**scenario, "seed": seed}})
        ablations = {"signals": not args.no_signals, "memory": not args.no_memory}
        policies = {s: {"artifact": getattr(args, s.lower()), "parameters": {"ablations": ablations}}
                    for s in ("Human", "Zombie") if getattr(args, s.lower())}
        if split == "test" and (args.no_signals or args.no_memory):
            raise ValueError("Sealed ablations require a separately frozen selection recipe")
        selection = read_json(args.selection) if args.selection else None
        options = deepcopy(selection["settings"]) if selection else MARLConfig().to_dict()
        for name in ("device", "env_workers", "cpu_threads"):
            if getattr(args, name) is not None:
                options[name] = getattr(args, name)
        opponent = args.opponent or (selection or {}).get("condition", {}).get("opponent", "fixed")
        result = evaluate(cases, policies, args.output, settings=options, split=split,
                          selection=selection, opponent=opponent)
    elif args.command == "tune":
        from .tuning import tune
        _, settings, _ = _recipe(args.recipe)
        settings.decisions = args.decisions
        result = tune(args.splits, args.output, settings, training_seeds=list(map(int, args.training_seeds.split(","))), search=not args.fixed, resume=args.resume, decision_budget=args.total_budget)
    else:
        from ..storage import History
        from ..visualization import project_state
        from .emergence import persistent_groups
        history = History(args.history, read_only=True)
        try:
            horizon = int(float(history.state_at()["time"]))
            samples = ({"time": second, "agents": project_state(history.state_at(second), second)["agents"]} for second in range(horizon + 1))
            result = persistent_groups(samples, radius=args.radius, minimum_duration=args.duration)
            from .emergence import interaction_metrics,cooperation_assessment
            result["interactions"]=interaction_metrics(history.events(),history.state_at().get('occurrences',{}))
            result["assessment"]=cooperation_assessment(persistent_groups=len(result["groups"]))
            write_json(args.output, result, exclusive=True)
        finally:
            history.close()
    print(json.dumps(result, indent=2, allow_nan=False))
    return 2 if result.get("status") in ("FAIL", "NO_ELIGIBLE_POLICY") else 0
