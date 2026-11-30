"""Bounded search and immutable validation-only model selection."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from ._io import digest, file_digest, write_json
from .config import MARLConfig
from .evaluation import aggregate, evaluate
from .experiments import ScenarioSplits

GRID = ({"id": "lr1e-4_clip0.1", "learning_rate": .0001, "clip": .1},
        {"id": "lr1e-4_clip0.2", "learning_rate": .0001, "clip": .2},
        {"id": "lr3e-4_clip0.1", "learning_rate": .0003, "clip": .1},
        {"id": "lr3e-4_clip0.2", "learning_rate": .0003, "clip": .2})


def rank_trials(trials, baselines, species, *, opponent_weights=None, tolerance=.05):
    """Choose the baseline before applying the same survival guard to all trials."""
    if species not in ("Human", "Zombie") or not baselines or tolerance < 0:
        raise ValueError("Species, baseline set and nonnegative tolerance required")

    def summarize(item):
        if item["report"].get("split") != "validation":
            raise ValueError("Search can consume validation outcomes only")
        return {"id": item["id"], "checkpoint": item.get("checkpoint", 0),
                **aggregate(item["report"], species, opponent_weights)}

    reference = min((summarize(b) for b in baselines), key=lambda x: (-x["cohort_score"], x["id"], x["checkpoint"]))
    ranked = [summarize(t) for t in trials]
    for row in ranked:
        row["eligible"] = row["initial_survival_fraction"] >= reference["initial_survival_fraction"] - tolerance
        row["individual_change"] = row["initial_survival_fraction"] - reference["initial_survival_fraction"]
    eligible = sorted((x for x in ranked if x["eligible"]), key=lambda x: (-x["cohort_score"], x["id"], x["checkpoint"]))
    return {"species": species, "baseline": reference, "trials": ranked,
            "selected": eligible[0] if eligible else None, "guard_tolerance": tolerance,
            "rule": "validation cohort score; equal family weights; fixed opponent mixture; ID then earlier checkpoint ties"}


def freeze_selection(path, *, artifacts, split_manifest, settings, validation, baselines, ranking=None,
                     policies=None, opponent=None):
    """Freeze legacy artifact selection or a complete v2 evaluation condition.

    Explicit ``policies`` (including an empty mapping for utility-only worlds)
    opts into v2: both factions, runtime settings and full partition coverage
    are bound to the actual validation reports.
    """
    from .evaluation import verify_report, policy_from_spec, policy_identity, execution_profile
    splits = ScenarioSplits(split_manifest)
    settings = MARLConfig.from_dict(settings)
    validation = list(validation)
    if any(report.get("split") != "validation" for report in validation):
        raise ValueError("Selection cannot use held-out or training outcomes")
    for report in validation:
        verify_report(report)
    if set(artifacts) - {"Human", "Zombie"}:
        raise ValueError("Selected artifact keys must be Human or Zombie")
    strict = policies is not None
    if strict:
        if not validation:
            raise ValueError("A condition requires completed validation evidence")
        if not isinstance(policies, dict) or set(policies) - {"Human", "Zombie"}:
            raise ValueError("Condition policy keys must be Human or Zombie")
        for species, artifact in artifacts.items():
            spec = policies.get(species)
            if not isinstance(spec, dict) or not spec.get("artifact") or Path(spec["artifact"]).resolve() != Path(artifact).resolve():
                raise ValueError("Selected artifacts differ from the declared condition policies")
        policy_artifacts = {species for species, spec in policies.items() if isinstance(spec, dict) and spec.get("artifact")}
        if policy_artifacts != set(artifacts):
            raise ValueError("Every condition actor artifact must be explicitly pinned")
        models = {species: policy_from_spec(policies.get(species, species + "DefaultModel"), species,
                                            device=settings.device)
                  for species in ("Human", "Zombie")}
    else:
        models = {species: policy_from_spec({"artifact": str(artifact)}, species, device=settings.device)
                  for species, artifact in artifacts.items()}
    pins = {species: model.manifest() for species, model in models.items()}
    manifest = {"schema": "zombie-sim/selected-marl-v2" if strict else "zombie-sim/selected-marl-v1",
                "selection_split": "validation", "split_manifest_sha256": splits.sha256,
                "settings": settings.to_dict(),
                "artifacts": {s: file_digest(Path(p) / "manifest.json") for s, p in artifacts.items()},
                "artifact_paths": {s: str(Path(p).resolve()) for s, p in artifacts.items()},
                "model_manifests": pins,
                "validation_outcomes": [r["outcomes_sha256"] for r in validation],
                "baselines": deepcopy(baselines), "ranking": ranking,
                "normalization": "fixed physical scales; no fitted held-out statistics",
                "thresholds": {"cohort_effect": .05, "initial_survival_decline": .05},
                "analysis_sources": {name: file_digest(Path(__file__).with_name(name)) for name in ("evaluation.py", "statistics.py", "tuning.py")}}
    if strict:
        opponent = validation[0].get("opponent", "fixed") if opponent is None else opponent
        if not isinstance(opponent, str) or not opponent:
            raise ValueError("A nonempty condition label is required")
        identities = {species: policy_identity(pin) for species, pin in pins.items()}
        profile = execution_profile(settings)
        expected = splits.load("validation", purpose="selection")
        case_keys = [(case["instance_id"], case["scenario"]["seed"], case["family"]) for case in expected]
        for report in validation:
            if report.get("opponent", "fixed") != opponent:
                raise ValueError("Validation opponent label differs from the condition")
            if execution_profile(report["settings"]) != profile:
                raise ValueError("Validation execution profile differs from the condition")
            reported = {species: policy_identity(pin) for species, pin in report.get("policy_manifests", {}).items()}
            if reported != identities:
                raise ValueError("Validation policies differ from the condition")
            observed = [(row["scenario_id"], row["scenario_seed"], row["family"]) for row in report["rows"]]
            if observed != case_keys:
                raise ValueError("Validation must cover the complete declared partition in order")
        manifest["split_manifest_path"] = str(splits.path)
        manifest["condition"] = {"opponent": opponent, "policy_identities": identities,
                                 "execution_profile": profile,
                                 "partitions": {name: deepcopy(splits.manifest["partitions"][name])
                                                for name in ("validation", "test")}}
    manifest["sha256"] = digest(manifest)
    path = Path(path)
    if path.exists():
        from ._io import read_json
        if digest(read_json(path)) != digest(manifest):
            raise ValueError("Existing selection differs from the resumed decision")
    else:
        write_json(path, manifest, exclusive=True)
    return manifest


def tune(split_manifest, output, settings, *, training_seeds, search=True, resume=False, decision_budget=None):
    """Execute explicitly budgeted trials. A no-search arm is preregistered too.

    This procedure ranks configurations across training seeds. It keeps each
    replicate and selects the first declared replicate's deployment checkpoint;
    it never chooses the luckiest training seed by its validation score.
    """
    from .trainer import train
    settings = MARLConfig.from_dict(settings)
    if not training_seeds or len(set(training_seeds)) != len(training_seeds):
        raise ValueError("Declare distinct network initialization seeds")
    splits = ScenarioSplits(split_manifest)
    training, validation = splits.load("train", purpose="training"), splits.load("validation", purpose="tuning")
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=resume)
    configurations = list(GRID) if search else [{"id": "fixed-default", "learning_rate": settings.learning_rate, "clip": settings.clip}]
    search_manifest = {"schema": "zombie-sim/search-v1", "configurations": configurations,
                       "settings": settings.to_dict(), "training_seeds": list(training_seeds),
                       "split_manifest_sha256": splits.sha256, "decision_budget_per_trial": settings.decisions,
                       "budget_unit": "total learning decisions across active species; complete-world overshoot retained",
                       "nominal_total_decisions": settings.decisions * len(configurations) * len(training_seeds),
                       "retry_policy": "retain failures; no automatic retries", "milestone": "first completed update at/after target",
                       "opponents": {"fixed_utility": 1.}, "tie_rule": "configuration ID then earlier update",
                       "baseline_set": ["utility", "random", "neutral_random", "neutral_utility"]}
    from ._io import read_json
    search_path=output / "search.json"
    if search_path.exists():
        if not resume or digest(read_json(search_path))!=digest(search_manifest):raise ValueError("Resumed search recipe changed")
    else:write_json(search_path,search_manifest,exclusive=True)
    jobs=[{"id":f"{c['id']}:seed-{seed}","configuration":c['id'],"seed":seed} for c in configurations for seed in training_seeds]
    def recover_usage(row):
        import sqlite3
        count=0
        for shard in (output/row['configuration']/f"seed-{row['seed']}"/'training').glob('**/rollout.sqlite'):
            with sqlite3.connect(f'file:{shard}?mode=ro',uri=True) as connection:
                count+=connection.execute('SELECT COUNT(*) FROM decisions').fetchone()[0]
        return count
    ledger=TuningLedger(output/"ledger.json",jobs,decision_budget if decision_budget is not None else search_manifest['nominal_total_decisions'],resume=resume,recover_usage=recover_usage)
    baselines = {s: [] for s in ("Human", "Zombie")}
    for name in search_manifest["baseline_set"]:
        for species in baselines:
            policy = {species: (species + "DefaultModel" if name == "utility" else "randomLegal/v1" if name == "random" else name)}
            baseline_path=output / "baselines" / f"{name}-{species.lower()}"
            report = read_json(baseline_path/"report.json") if resume and (baseline_path/"report.json").exists() else evaluate(validation, policy, baseline_path, settings=settings, split="validation", opponent="fixed_utility")
            baselines[species].append({"id": name, "report": report})
    trials = []
    for config in configurations:
        reports, runs = [], []
        for seed_index, seed in enumerate(training_seeds):
            job_id=f"{config['id']}:seed-{seed}"
            existing=ledger.get(job_id)
            if existing['status']=='COMPLETE':
                runs.append(existing['payload']['run']);reports.extend((s,r) for s,r in existing['payload']['reports']);continue
            if not ledger.launch(job_id, required_decisions=settings.decisions):continue
            options = settings.to_dict()
            options.update(seed=seed, learning_rate=config["learning_rate"], clip=config["clip"],
                           scenarios=[{**case["scenario"], "family": case["family"], "stage": case["stage"], "split": "train"} for case in training])
            options["train_seeds"] = tuple(case["scenario"]["seed"] for case in training)
            options["validation_seeds"] = tuple(splits.manifest["partitions"]["validation"]["seeds"])
            options["evaluation_seeds"] = tuple(splits.manifest["partitions"]["test"]["seeds"])
            directory = output / config["id"] / f"seed-{seed}"
            try:
                run = train(training[0]["scenario"], directory / "training", options)
            except Exception as error:
                import sqlite3
                charged=0
                for shard in directory.glob('training/**/rollout.sqlite'):
                    with sqlite3.connect(f'file:{shard}?mode=ro',uri=True) as connection:
                        charged+=connection.execute('SELECT COUNT(*) FROM decisions').fetchone()[0]
                ledger.charge(job_id,charged);ledger.finish(job_id,failure=f'{type(error).__name__}: {error}');continue
            ledger.charge(job_id,int(run['actual_decisions']))
            start_reports=len(reports)
            policies = {s: {"artifact": p} for s, p in run["artifacts"].items()}
            # Each focal species faces the same fixed utility opponent mixture.
            for species in run["artifacts"]:
                report = evaluate(validation, {species: policies[species]}, directory / f"validation-{species.lower()}",
                                  settings=options, split="validation", opponent="fixed_utility")
                for row in report["rows"]:
                    row["training_seed"] = seed
                report["outcomes_sha256"] = digest(report["rows"])
                write_json(directory / f"validation-{species.lower()}" / "report.json", report)
                reports.append((species, report))
            runs.append(run)
            if all(r['status']=='PASS' for _,r in reports[start_reports:]):
                ledger.finish(job_id,{'run':run,'reports':reports[start_reports:]})
            else:ledger.finish(job_id,failure='validation contains failed or missing outcomes')
        by_species = {}
        for species in (runs[0]["artifacts"] if runs else (['Human','Zombie'] if settings.species=='both' else [settings.species])):
            selected_reports = [r for s, r in reports if s == species]
            if not selected_reports:
                by_species[species]={'split':'validation','status':'FAIL','rows':[],'expected_cases':len(validation)*len(training_seeds),'opponent':'fixed_utility','outcomes_sha256':digest([])}
                continue
            combined = deepcopy(selected_reports[0])
            combined["rows"] = [row for r in selected_reports for row in r["rows"]]
            combined["expected_cases"] = len(validation)*len(training_seeds)
            combined["status"] = "PASS" if len(runs)==len(training_seeds) and all(r["status"] == "PASS" for r in selected_reports) else "FAIL"
            combined["outcomes_sha256"] = digest(combined["rows"])
            by_species[species] = combined
        trials.append({"id": config["id"], "runs": runs, "reports": by_species})
        write_json(output / "progress.json", {"trials": trials, "complete": False})
    rankings, selected_artifacts, selected_reports = {}, {}, []
    for species in trials[0]["reports"]:
        ranking = rank_trials([{"id": t["id"], "report": t["reports"][species]} for t in trials if t["reports"][species]["status"]=="PASS"], baselines[species], species,
                              opponent_weights={"fixed_utility": 1.})
        rankings[species] = ranking
        if ranking["selected"]:
            trial = next(t for t in trials if t["id"] == ranking["selected"]["id"])
            selected_artifacts[species] = trial["runs"][0]["artifacts"][species]
            selected_reports.append(trial["reports"][species])
    result = {"rankings": rankings, "artifacts": selected_artifacts, "complete": True,
              "status": "SELECTED" if len(selected_artifacts) == len(rankings) else "NO_ELIGIBLE_POLICY", "trial_ledger":ledger.state}
    if result["status"] == "SELECTED":
        result["selection"] = freeze_selection(output / "selection.json", artifacts=selected_artifacts, split_manifest=split_manifest,
                                                settings=settings, validation=selected_reports, baselines=search_manifest["baseline_set"], ranking=rankings)
    write_json(output / "result.json", result)
    return result


class TuningLedger:
    """Durable trial scheduling, with charged failures and completed-trial resume."""
    def __init__(self, path, trials, budget, *, resume=False, recover_usage=None):
        from ._io import read_json
        if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
            raise ValueError("A nonnegative integer decision budget is required")
        self.path = Path(path)
        trials = deepcopy(list(trials))
        if len({x['id'] for x in trials}) != len(trials):
            raise ValueError("Trial IDs must be unique")
        identity = digest({'trials': trials, 'budget': budget})
        if self.path.exists():
            if not resume:raise FileExistsError("Search ledger already exists")
            self.state = read_json(self.path)
            if self.state.get('identity') != identity:raise ValueError("Resumed search differs from its frozen recipe")
            if self.state.get('sha256') != digest({k:v for k,v in self.state.items() if k!='sha256'}):raise ValueError("Search ledger checksum mismatch")
            for row in self.state['trials']:
                if row['status']=='RUNNING':
                    if recover_usage is not None:
                        observed=recover_usage(row)
                        charged=row['attempts'][-1]['consumed']
                        if isinstance(observed,bool) or not isinstance(observed,int) or observed<charged:raise ValueError('Invalid recovered decision usage')
                        self.state['consumed']+=observed-charged;row['attempts'][-1]['consumed']=observed
                    row['status']='FAILED';row['failure']='interrupted';row['attempts'][-1]['status']='INCOMPLETE'
        else:
            self.state={'schema':'zombie-sim/tuning-ledger-v1','identity':identity,'budget':budget,'consumed':0,
                'trials':[{**x,'status':'PENDING','attempts':[]} for x in trials]}
        self._save()

    def _save(self):
        self.state.pop('sha256',None);self.state['sha256']=digest(self.state)
        write_json(self.path,self.state)

    def get(self, trial):return next(x for x in self.state['trials'] if x['id']==trial)

    def launch(self, trial, *, required_decisions=1):
        if isinstance(required_decisions, bool) or not isinstance(required_decisions, int) or required_decisions <= 0:
            raise ValueError('required_decisions must be a positive integer')
        row=self.get(trial)
        if row['status']!='PENDING' or self.state['budget']-self.state['consumed'] < required_decisions:return False
        row['status']='RUNNING';row['attempts'].append({'status':'RUNNING','consumed':0,'required_decisions':required_decisions});self._save();return True

    def charge(self, trial, decisions):
        if isinstance(decisions,bool) or not isinstance(decisions,int) or decisions<0:raise ValueError('Invalid consumed decisions')
        row=self.get(trial)
        if row['status']!='RUNNING':raise ValueError('Only a running trial can consume decisions')
        row['attempts'][-1]['consumed']+=decisions;self.state['consumed']+=decisions;self._save()

    def finish(self, trial, payload=None, *, failure=None):
        row=self.get(trial)
        if row['status']!='RUNNING':raise ValueError('Trial is not running')
        row['status']='FAILED' if failure else 'COMPLETE';row['attempts'][-1]['status']=row['status']
        if failure:row['failure']=str(failure)
        else:row['payload']=deepcopy(payload)
        self._save()
        return deepcopy(row)

    def eligible(self):return [deepcopy(x) for x in self.state['trials'] if x['status']=='COMPLETE']


def verify_selection(selection, *, verify_artifacts=True):
    """Verify every frozen analysis input before any sealed-data read."""
    from ._io import read_json
    value=read_json(selection) if isinstance(selection,(str,Path)) else deepcopy(selection)
    if value.get('sha256')!=digest({k:v for k,v in value.items() if k!='sha256'}):raise ValueError('Selection manifest checksum mismatch')
    if value.get('selection_split')!='validation':raise ValueError('Selection must originate in validation')
    for name,pin in value.get('analysis_sources',{}).items():
        if Path(name).name!=name or file_digest(Path(__file__).with_name(name))!=pin:raise ValueError('Selection analysis source changed')
    if verify_artifacts:
        for species,pin in value.get('artifacts',{}).items():
            if file_digest(Path(value['artifact_paths'][species])/'manifest.json')!=pin:raise ValueError('Selected artifact changed')
    if value.get("schema") == "zombie-sim/selected-marl-v2":
        from .evaluation import execution_profile, policy_identity
        condition = value.get("condition", {})
        if set(condition.get("policy_identities", {})) != {"Human", "Zombie"}:
            raise ValueError("A frozen condition must bind both faction policies")
        if condition["execution_profile"] != execution_profile(value["settings"]):
            raise ValueError("Selection execution profile is inconsistent")
        identities = {species: policy_identity(pin) for species, pin in value["model_manifests"].items()}
        if identities != condition["policy_identities"]:
            raise ValueError("Selection policy identity is inconsistent")
        splits = ScenarioSplits(value["split_manifest_path"])
        if splits.sha256 != value["split_manifest_sha256"]:
            raise ValueError("Selected split manifest changed")
        if condition["partitions"] != {name: splits.manifest["partitions"][name] for name in ("validation", "test")}:
            raise ValueError("Selected partition metadata changed")
    return value
