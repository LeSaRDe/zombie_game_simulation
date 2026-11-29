"""Validated, serializable CPU-first training settings."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import math


@dataclass
class MARLConfig:
    decisions: int = 8192
    rollout: int = 8192
    epochs: int = 4
    sequence_length: int = 32
    burn_in: int = 16
    minibatch: int = 256
    hidden_size: int = 128
    learning_rate: float = .0003
    clip: float = .2
    entropy: float = .01
    value_coefficient: float = .5
    max_grad_norm: float = .5
    kl_target: float = .02
    alpha: float = .25
    eta: float = .5
    q_human: float = 0.
    q_zombie: float = 0.
    beta: float = 0.
    tau: float = 120.
    seed: int = 20261129
    train_seeds: tuple[int, ...] = tuple(range(10000, 10010))
    validation_seeds: tuple[int, ...] = tuple(range(20000, 20020))
    evaluation_seeds: tuple[int, ...] = tuple(range(30000, 30030))
    species: str = "both"
    algorithm: str = "mappo"
    estimator: str = "gae"
    device: str = "cpu"
    env_workers: int = 1
    cpu_threads: int = 1
    candidate_limit: int = 128
    max_episodes: int = 10000
    buffer_limit: int = 8192
    min_free_bytes: int = 1024 ** 3
    scenarios: list[dict] | None = None

    def __post_init__(self):
        positive = ("decisions", "rollout", "epochs", "sequence_length", "minibatch",
                    "hidden_size", "env_workers", "cpu_threads", "candidate_limit",
                    "max_episodes", "buffer_limit")
        for name in positive + ("burn_in", "min_free_bytes", "seed"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < (1 if name in positive else 0):
                raise ValueError(f"{name} must be an integer >= {1 if name in positive else 0}")
        if self.hidden_size != 128 or self.candidate_limit < 29:
            raise ValueError("Version 1 uses hidden_size=128; candidate_limit must preserve 29 action kinds")
        # A shuffled minibatch may consist of one-step controller tails, each
        # carrying its own burn-in, plus one final full loss-bearing sequence.
        recurrent_records = (self.minibatch - 1) * (self.burn_in + 1) + self.sequence_length + self.burn_in
        if self.buffer_limit < recurrent_records:
            raise ValueError(f"buffer_limit must hold the recurrent minibatch plus burn-in ({recurrent_records} records)")
        for name in ("learning_rate", "clip", "entropy", "value_coefficient", "max_grad_norm", "kl_target"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and nonnegative")
        if self.learning_rate == 0 or self.max_grad_norm == 0 or not 0 < self.clip < 1 or self.kl_target == 0:
            raise ValueError("Learning rate, gradient bound, KL target must be positive; clip must lie in (0,1)")
        if self.species not in ("both", "Human", "Zombie") or self.algorithm not in ("mappo", "ippo"):
            raise ValueError("Unknown species or algorithm")
        if self.estimator not in ("gae", "mc"):
            raise ValueError("estimator must be gae or mc")
        if self.algorithm == "ippo":
            self.estimator = "mc"
        if self.device != "cpu" and not self.device.startswith("cuda"):
            raise ValueError("device must be cpu or a CUDA device")
        namespaces = []
        for name in ("train_seeds", "validation_seeds", "evaluation_seeds"):
            values = tuple(getattr(self, name))
            if not values or any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in values) or len(set(values)) != len(values):
                raise ValueError(f"{name} requires distinct nonnegative integer seeds")
            setattr(self, name, values)
            namespaces.append(set(values))
        if any(namespaces[i] & namespaces[j] for i in range(3) for j in range(i)):
            raise ValueError("Training, validation and evaluation seeds must be disjoint")
        if self.scenarios is not None:
            if not isinstance(self.scenarios, list) or not self.scenarios or any(not isinstance(s, dict) for s in self.scenarios):
                raise ValueError("scenarios must be a nonempty list of training scenarios")
            if any(s.get("split", "train") != "train" for s in self.scenarios):
                raise ValueError("Training cannot consume validation or sealed test scenarios")
        self.objective  # Validate reward semantics at the configuration boundary.

    @property
    def objective(self):
        from .rewards import Objective
        return Objective(**{k: getattr(self, k) for k in ("alpha", "eta", "q_human", "q_zombie", "beta", "tau")})

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, value):
        if isinstance(value, cls):
            return cls(**value.to_dict())
        unknown = set(value) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"Unknown MARL settings: {', '.join(sorted(unknown))}")
        return cls(**value)

