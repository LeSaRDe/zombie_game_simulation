"""Paired, crossed resampling of training seeds and scenario worlds."""
import math
import random
import statistics


def _quantile(values, q):
    values = sorted(values)
    position = q * (len(values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (position - lower) * (values[upper] - values[lower])


def interquartile_mean(values):
    """Mean of the central probability mass, including fractional edge weights."""
    values = sorted(float(v) for v in values)
    if not values or any(not math.isfinite(v) for v in values):
        raise ValueError("A finite nonempty sample is required")
    n = len(values)
    return sum(v * max(0., min((i + 1) / n, .75) - max(i / n, .25)) for i, v in enumerate(values)) / .5


def paired_interval(records, *, repetitions=2000, seed=0, field="difference", design="crossed", indices=None):
    """Each row is an independent training-seed × family × world comparison.

    No agent is a replication. Missing/failed pairs are errors, not observations
    silently dropped from uncertainty estimates. Families have equal weight.
    """
    if repetitions < 100 and indices is None:
        raise ValueError("At least 100 resamples required")
    if design not in ("crossed", "nested"):
        raise ValueError("Sampling design must be crossed or nested")
    cells = {}
    for row in records:
        key = (row["training_seed"], row["family"], row["scenario_id"])
        if key in cells or row.get("status", "PASS") != "PASS" or not math.isfinite(row[field]):
            raise ValueError("Comparison contains duplicate, failed or nonfinite pairs")
        cells[key] = row[field]
    seeds = sorted({k[0] for k in cells})
    families = sorted({k[1] for k in cells})
    if len(seeds) < 2 or not families:
        raise ValueError("Uncertainty requires at least two independent training seeds")
    worlds = {f: sorted({k[2] for k in cells if k[1] == f}) for f in families}
    nested_worlds = {s: {f: sorted({k[2] for k in cells if k[0] == s and k[1] == f}) for f in families} for s in seeds}
    if any(not nested_worlds[s][f] for s in seeds for f in families):
        raise ValueError("Every training seed must cover each declared family")
    if design == "crossed" and any((s, f, w) not in cells for s in seeds for f in families for w in worlds[f]):
        raise ValueError("Paired crossed comparison must cover the declared seed/world grid")

    def aggregate(sampled_seeds, sampled_worlds):
        return statistics.fmean(statistics.fmean(cells[s, f, w] for s in sampled_seeds for w in sampled_worlds[f]) for f in families)

    def nested_aggregate(sampled_seeds, sampled_worlds):
        return statistics.fmean(statistics.fmean(statistics.fmean(cells[s, f, w] for w in sampled_worlds[i][f]) for i, s in enumerate(sampled_seeds)) for f in families)

    seed_means = [statistics.fmean(statistics.fmean(cells[s, f, w] for w in nested_worlds[s][f]) for f in families) for s in seeds]
    point = statistics.fmean(seed_means)
    rng = random.Random(seed)
    replicates = []
    for draw in (indices if indices is not None else [None] * repetitions):
        sampled_seeds = [seeds[i] for i in draw["training"]] if draw is not None else rng.choices(seeds, k=len(seeds))
        if design == "crossed":
            sampled_worlds = {f: [worlds[f][i] for i in draw["worlds"][f]] if draw is not None else rng.choices(worlds[f], k=len(worlds[f])) for f in families}
            replicates.append(aggregate(sampled_seeds, sampled_worlds))
        else:
            sampled_worlds = [{f: [nested_worlds[s][f][j] for j in draw["worlds"][i][f]] if draw is not None else rng.choices(nested_worlds[s][f], k=len(nested_worlds[s][f])) for f in families} for i, s in enumerate(sampled_seeds)]
            replicates.append(nested_aggregate(sampled_seeds, sampled_worlds))
    if not replicates:
        raise ValueError("At least one explicit resampling index fixture required")
    bootstrap = [_quantile(replicates, .025), _quantile(replicates, .975)]
    # Conservative small-training-replication calibration, frozen with the recipe.
    t975 = [None, 12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262,
            2.228, 2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093,
            2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]
    critical = t975[min(len(seeds) - 1, 30)]
    radius = critical * statistics.stdev(seed_means) / math.sqrt(len(seeds))
    calibrated = [min(bootstrap[0], point - radius), max(bootstrap[1], point + radius)]
    return {"mean": point, "bootstrap_95": bootstrap, "calibrated_95": calibrated,
            "training_seeds": len(seeds), "worlds_per_family": {f: len(w) for f, w in worlds.items()},
            "per_training_seed": dict(zip(map(str, seeds), seed_means)), "resamples": len(replicates),
            "interquartile_mean": interquartile_mean(seed_means), "resampled_means": replicates,
            "method": f"paired {design} seed/world bootstrap; equal family weights; training-seed t calibration"}


def capability_gate(cohort_interval, individual_change, minimum_effect=.05, tolerance=.05):
    return {"pass": cohort_interval["mean"] >= minimum_effect and cohort_interval["calibrated_95"][0] > 0 and individual_change >= -tolerance,
            "minimum_effect": minimum_effect, "individual_tolerance": tolerance,
            "cohort_effect": cohort_interval["mean"], "individual_change": individual_change}
