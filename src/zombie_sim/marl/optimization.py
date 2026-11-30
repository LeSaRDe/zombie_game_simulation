"""Recurrent PPO over controller sequences and separate global critic sequences."""
from __future__ import annotations

from contextlib import ExitStack, nullcontext
import json
import math
from pathlib import Path
import sqlite3
import tempfile

from .trajectories import advantage_statistics, stable_seed


def masked_log_probs(logits, mask):
    import torch
    mask = mask.bool()
    if logits.shape != mask.shape or not bool(mask.any(-1).all()):
        raise ValueError("Every categorical row requires a valid candidate and an equal-shaped mask")
    if not bool(torch.isfinite(logits[mask]).all()):
        raise FloatingPointError("Nonfinite valid policy logits")
    return torch.log_softmax(logits.masked_fill(~mask, -torch.inf), dim=-1)


def masked_full_kl(old_log_probs, new_log_probs, mask):
    """KL(old||new) over the entire saved valid candidate distribution."""
    import torch
    valid = mask.bool()
    old_log_probs = old_log_probs.detach()
    old = torch.where(valid, old_log_probs, torch.zeros_like(old_log_probs))
    new = torch.where(valid, new_log_probs, torch.zeros_like(new_log_probs))
    probabilities = torch.where(valid, old.exp(), torch.zeros_like(old))
    # Identical float32 distributions may accumulate a few negative ulps.
    return (probabilities * (old - new)).sum(-1).clamp_min(0.)


def ppo_loss(logits, mask, actions, old_log_probs, advantages, *, clip=.2, entropy_coefficient=.01):
    """Pure PPO objective; advantages have already been mixed then normalized."""
    import torch
    old_log_probs, advantages = old_log_probs.detach(), advantages.detach()
    if not bool(torch.isfinite(old_log_probs[mask.bool()]).all() and torch.isfinite(advantages).all()):
        raise FloatingPointError("Nonfinite behavior probabilities or advantages")
    current = masked_log_probs(logits, mask)
    indices = actions.long().reshape(-1, 1)
    if not bool(mask.bool().gather(-1, indices).all()):
        raise ValueError("A masked/padded action cannot contribute a PPO ratio")
    selected = current.gather(-1, indices).squeeze(-1)
    prior = old_log_probs.gather(-1, indices).squeeze(-1)
    ratio = (selected - prior).exp()
    surrogate = torch.minimum(ratio * advantages, ratio.clamp(1. - clip, 1. + clip) * advantages)
    safe = torch.where(mask.bool(), current, torch.zeros_like(current))
    entropy = -(torch.where(mask.bool(), current.exp(), torch.zeros_like(current)) * safe).sum(-1)
    kl = masked_full_kl(old_log_probs, current, mask)
    return {"loss": (-surrogate - entropy_coefficient * entropy).mean(), "policy_loss": -surrogate.mean(),
            "entropy": entropy.mean(), "kl": kl.mean(), "ratio": ratio,
            "clip_fraction": ((ratio - 1.).abs() > clip).float().mean()}


def _local(data, device):
    from .encoding import EncodedObservation, collate
    from .candidates import CandidateSet
    return collate([EncodedObservation.from_record(data["encoded"])], [CandidateSet.from_record(data["candidates"])], device=device)


def _hidden(value, size, device):
    import torch
    return torch.zeros(1, size, device=device) if value is None else torch.tensor(value, dtype=torch.float32, device=device).reshape(1, size)


def _actor_sequence(actor, sequence, rows, settings, statistics, *, gradients=True):
    import torch
    hidden = _hidden(json.loads(rows[0]["data"])["hidden"], actor.hidden_size, settings.device)
    totals = {"loss": None, "policy_loss": 0., "entropy": 0., "kl": 0., "clip_fraction": 0., "count": 0}
    for row in rows:
        data = json.loads(row["data"])
        batch = _local(data, settings.device)
        bearing = row["id"] >= sequence["start"]
        with torch.set_grad_enabled(gradients and bearing):
            logits, hidden = actor(batch, hidden)
            if not bearing:
                hidden = hidden.detach()
                continue
            old = torch.full_like(logits, -1e30)
            old[0, :len(data["old_log_probs"]) ] = torch.tensor(data["old_log_probs"], device=settings.device)
            advantage = (row["advantage"] - statistics["mean"]) / statistics["std"]
            result = ppo_loss(logits, batch["candidate_mask"], torch.tensor([data["choice"]], device=settings.device),
                              old, torch.tensor([advantage], dtype=torch.float32, device=settings.device),
                              clip=settings.clip, entropy_coefficient=settings.entropy)
            totals["loss"] = result["loss"] if totals["loss"] is None else totals["loss"] + result["loss"]
            for key in ("policy_loss", "entropy", "kl", "clip_fraction"):
                totals[key] += float(result[key].detach())
            totals["count"] += 1
    return totals


def _sequence_order(episodes, species, kind, rng):
    """Shuffle sequence references on disk; never shuffle recurrent steps."""
    # SQLite external sorting bounds memory even for many complete episodes.
    descriptor, name = tempfile.mkstemp(prefix="marl-sequence-order-", suffix=".sqlite")
    import os
    os.close(descriptor)
    order = sqlite3.connect(name)
    order.execute("PRAGMA cache_size=-2048")
    order.execute("PRAGMA temp_store=FILE")
    order.execute("CREATE TABLE sequence_order(position INTEGER,episode INTEGER,sequence INTEGER)")
    try:
        for episode_index, episode in enumerate(episodes):
            with episode.open() as store:
                for sequence in store.rows("SELECT id FROM sequences WHERE kind=? AND species=?", (kind, species)):
                    order.execute("INSERT INTO sequence_order VALUES(?,?,?)", (rng.randrange(2**63 - 1), episode_index, sequence[0]))
        order.commit()
        for episode_index, sequence_id in order.execute("SELECT episode,sequence FROM sequence_order ORDER BY position,episode,sequence"):
            with episodes[episode_index].open() as store:
                sequence = dict(store.connection.execute("SELECT * FROM sequences WHERE id=?", (sequence_id,)).fetchone())
                yield episodes[episode_index], sequence, store.sequence_rows(sequence)
    finally:
        order.close()
        Path(name).unlink(missing_ok=True)


def _actor_update(actor, optimizer, episodes, species, settings, rng, statistics, execution=None):
    import torch
    actor.train()
    totals = {"policy_loss": 0., "entropy": 0., "kl": 0., "clip_fraction": 0., "gradient_norm": 0.,
              "actor_steps": 0, "actor_decisions": 0, "epochs_completed": 0, "early_stop": False}
    for epoch in range(settings.epochs):
        order = _sequence_order(episodes, species, "actor", rng)
        exhausted = False
        while not exhausted:
            minibatch, count = [], 0
            while count < settings.minibatch:
                try:
                    episode, sequence, rows = next(order)
                except StopIteration:
                    exhausted = True
                    break
                minibatch.append((sequence, rows))
                count += sum(row["id"] >= sequence["start"] for row in rows)
            if not count:
                break
            optimizer.zero_grad(set_to_none=True)
            batch_totals = {key: 0. for key in ("policy_loss", "entropy", "kl", "clip_fraction")}
            # Accumulate gradients sequence by sequence; graph memory is bounded by length.
            for sequence, rows in minibatch:
                result = _actor_sequence(actor, sequence, rows, settings, statistics)
                (result["loss"] / count).backward()
                for key in batch_totals:
                    batch_totals[key] += result[key]
            if batch_totals["kl"] / count > settings.kl_target:
                optimizer.zero_grad(set_to_none=True)
                totals["early_stop"] = True
                break
            norm = float(torch.nn.utils.clip_grad_norm_(actor.parameters(), settings.max_grad_norm))
            if not math.isfinite(norm):
                raise FloatingPointError("Nonfinite actor gradients")
            with execution.window("optimizer/actor/" + species) if execution else nullcontext():
                optimizer.step()
            # Check the full masked KL after the actual update as well as before it.
            post_kl = sum(_actor_sequence(actor, sequence, rows, settings, statistics, gradients=False)["kl"] for sequence, rows in minibatch) / count
            totals["actor_steps"] += 1
            totals["actor_decisions"] += count
            totals["gradient_norm"] += norm
            for key in batch_totals:
                totals[key] += batch_totals[key]
            totals["last_full_kl"] = post_kl
            if post_kl > settings.kl_target:
                totals["early_stop"] = True
                break
        order.close()
        totals["epochs_completed"] = epoch + 1
        if totals["early_stop"]:
            break
    denominator = max(1, totals["actor_decisions"])
    for key in ("policy_loss", "entropy", "kl", "clip_fraction"):
        totals[key] /= denominator
    totals["gradient_norm"] /= max(1, totals["actor_steps"])
    return totals


def _central_critic_sequence(critic, episode, sequence, rows, species, settings):
    import torch
    from .encoding import GlobalEncodedObservation, collate_global
    first = json.loads(rows[0]["data"])["species"][species]
    hidden = _hidden(first["hidden"], settings.hidden_size, settings.device)
    prefix = "human" if species == "Human" else "zombie"
    loss = None
    team_count, individual_count, team_error, individual_error = 0, 0, 0., 0.
    with episode.open() as store:
        for row in rows:
            data = json.loads(row["data"])["species"][species]
            bearing = row["id"] >= sequence["start"]
            batch = collate_global([GlobalEncodedObservation.from_record(data["encoded"])], device=settings.device)
            with torch.set_grad_enabled(bearing):
                result = critic(batch, hidden)
                hidden = result["hidden"]
                if not bearing:
                    hidden = hidden.detach()
                    continue
                prediction = result["team_value"].reshape(-1)[0]
                target = torch.tensor(row[prefix + "_return"], dtype=prediction.dtype, device=settings.device)
                # Value clipping uses the same old frozen behavior value as PPO collection.
                old = row[prefix + "_value"]
                clipped = old + (prediction - old).clamp(-settings.clip, settings.clip)
                team_loss = .5 * torch.maximum((prediction - target).square(), (clipped - target).square())
                team_count += 1
                team_error += float((prediction - target).square().detach())
                loss = team_loss if loss is None else loss + team_loss
                # Exactly one team loss per global boundary. Focal losses are separately averaged.
                focal_sum, focal_count = None, 0
                cursor = store.connection.execute("SELECT data,individual_return,individual_value FROM decisions WHERE boundary=? AND species=? ORDER BY id", (row["id"], species))
                while True:
                    focal_rows = cursor.fetchmany(min(settings.buffer_limit, settings.minibatch))
                    if not focal_rows:
                        break
                    focal = torch.tensor([json.loads(item["data"])["hidden_after"] for item in focal_rows], dtype=torch.float32, device=settings.device)
                    embeddings = result["embedding"].expand(len(focal_rows), -1)
                    values = critic.individual_value(embeddings, focal.detach()).reshape(-1)
                    targets = torch.tensor([item["individual_return"] for item in focal_rows], dtype=values.dtype, device=settings.device)
                    old_values = torch.tensor([item["individual_value"] for item in focal_rows], dtype=values.dtype, device=settings.device)
                    clipped_values = old_values + (values - old_values).clamp(-settings.clip, settings.clip)
                    errors = (values - targets).square()
                    focal_loss = .5 * torch.maximum(errors, (clipped_values - targets).square()).sum()
                    focal_sum = focal_loss if focal_sum is None else focal_sum + focal_loss
                    focal_count += len(focal_rows)
                    individual_error += float(errors.sum().detach())
                if focal_count:
                    loss = loss + focal_sum / focal_count
                    individual_count += focal_count
    return loss, team_count, individual_count, team_error, individual_error


def _local_critic_sequence(critic, sequence, rows, settings):
    import torch
    first = json.loads(rows[0]["data"])
    hidden = _hidden(first.get("critic_hidden"), settings.hidden_size, settings.device)
    loss, count, team_error, individual_error = None, 0, 0., 0.
    for row in rows:
        data = json.loads(row["data"])
        bearing = row["id"] >= sequence["start"]
        with torch.set_grad_enabled(bearing):
            result = critic(_local(data, settings.device), hidden)
            hidden = result["hidden"]
            if not bearing:
                hidden = hidden.detach()
                continue
            step = None
            for kind in ("team", "individual"):
                prediction = result[kind + "_value"].reshape(-1)[0]
                target = row[kind + "_return"]
                old = row[kind + "_value"]
                clipped = old + (prediction - old).clamp(-settings.clip, settings.clip)
                error = (prediction - target).square()
                term = .5 * torch.maximum(error, (clipped - target).square())
                step = term if step is None else step + term
                if kind == "team":
                    team_error += float(error.detach())
                else:
                    individual_error += float(error.detach())
            loss = step if loss is None else loss + step
            count += 1
    return loss, count, count, team_error, individual_error


def _critic_update(critic, optimizer, episodes, species, settings, rng, execution=None):
    import torch
    critic.train()
    result = {"critic_steps": 0, "team_value_targets": 0, "individual_value_targets": 0,
              "team_value_mse": 0., "individual_value_mse": 0., "critic_gradient_norm": 0.}
    for _ in range(settings.epochs):
        kind = "actor" if settings.algorithm == "ippo" else "team"
        optimizer.zero_grad(set_to_none=True)
        buffered = 0
        for episode, sequence, rows in _sequence_order(episodes, species, kind, rng):
            loss, team_count, individual_count, team_error, individual_error = (
                _local_critic_sequence(critic, sequence, rows, settings) if settings.algorithm == "ippo" else
                _central_critic_sequence(critic, episode, sequence, rows, species, settings))
            if not team_count:
                continue
            (settings.value_coefficient * loss).backward()
            buffered += team_count
            result["team_value_targets"] += team_count
            result["individual_value_targets"] += individual_count
            result["team_value_mse"] += team_error
            result["individual_value_mse"] += individual_error
            if buffered >= settings.minibatch:
                for parameter in critic.parameters():
                    if parameter.grad is not None:
                        parameter.grad.div_(buffered)
                norm = float(torch.nn.utils.clip_grad_norm_(critic.parameters(), settings.max_grad_norm))
                if not math.isfinite(norm):
                    raise FloatingPointError("Nonfinite critic gradients")
                with execution.window("optimizer/critic/" + species) if execution else nullcontext():
                    optimizer.step()
                optimizer.zero_grad(set_to_none=True)
                result["critic_steps"] += 1
                result["critic_gradient_norm"] += norm
                buffered = 0
        if buffered:
            for parameter in critic.parameters():
                if parameter.grad is not None:
                    parameter.grad.div_(buffered)
            norm = float(torch.nn.utils.clip_grad_norm_(critic.parameters(), settings.max_grad_norm))
            if not math.isfinite(norm):
                raise FloatingPointError("Nonfinite critic gradients")
            with execution.window("optimizer/critic/" + species) if execution else nullcontext():
                optimizer.step()
            result["critic_steps"] += 1
            result["critic_gradient_norm"] += norm
    result["team_value_mse"] /= max(1, result["team_value_targets"])
    result["individual_value_mse"] /= max(1, result["individual_value_targets"])
    result["critic_gradient_norm"] /= max(1, result["critic_steps"])
    return result


def recurrent_ppo_update(actors, critics, optimizers, episodes, settings, species, rng, *, policy_version=None, execution=None):
    """Real gradient updates; no heuristic teacher or fixed action preference."""
    for episode in episodes:
        episode.verify()
        with episode.open(read_only=False) as store:
            version = store.get_meta("policy_versions", {}).get(species)
            if policy_version is None:
                policy_version = version
            if version != policy_version:
                raise ValueError("policy_version_mismatch: stale rollout shard")
            mismatches = store.connection.execute("SELECT COUNT(*) FROM decisions WHERE species=? AND json_extract(data,'$.policy_version')!=?", (species, version)).fetchone()[0]
            if mismatches:
                raise ValueError("policy_version_mismatch: mixed behavior decisions")
            store.prepare_returns(settings.objective, estimator=settings.estimator, algorithm=settings.algorithm,
                                  sequence_length=settings.sequence_length, burn_in=settings.burn_in)
        episode.pin(commit=True)
    statistics = advantage_statistics(episodes, species)
    if not statistics["count"]:
        raise ValueError(f"Completed worlds contain no {species} learning decisions")
    actor_result = _actor_update(actors[species], optimizers[species + "_actor"], episodes, species, settings, rng, statistics, execution)
    critic_result = _critic_update(critics[species], optimizers[species + "_critic"], episodes, species, settings, rng, execution)
    result = {"species": species, "advantage_normalization": statistics, **actor_result, **critic_result}
    if not all(math.isfinite(value) for value in result.values() if isinstance(value, float)):
        raise FloatingPointError("Nonfinite PPO diagnostics")
    return result


ppo_update = recurrent_ppo_update
