"""Physical-time objective accounting, independent of neural libraries."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from fractions import Fraction
import math


def seconds(value):
    if isinstance(value, dict) and "numerator" in value:
        return float(Fraction(value["numerator"], value["denominator"]))
    return float(Fraction(value)) if isinstance(value, str) else float(value)


@dataclass(frozen=True)
class Objective:
    alpha: float = .25
    eta: float = .5
    q_human: float = 0.
    q_zombie: float = 0.
    beta: float = 0.
    tau: float = 120.

    def __post_init__(self):
        for name, value in asdict(self).items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and nonnegative")
        if self.alpha > 1 or self.tau == 0:
            raise ValueError("alpha must be in [0,1] and tau must be positive")

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, value):
        return cls(**value)


def _bounds(N0, T):
    if isinstance(N0, bool) or not math.isfinite(N0) or N0 <= 0 or int(N0) != N0:
        raise ValueError("N0 must be a fixed positive initial population")
    T = seconds(T)
    if not math.isfinite(T) or T <= 0:
        raise ValueError("T must be a positive finite horizon")
    return T


def discount_integral(rate, dt, beta=0.):
    dt = seconds(dt)
    if not all(math.isfinite(v) for v in (rate, dt, beta)) or dt < 0 or beta < 0:
        raise ValueError("Finite rate and nonnegative elapsed time/discount required")
    return rate * (dt if beta == 0 else -math.expm1(-beta * dt) / beta)


def discount_event(value, offset, beta=0.):
    offset = seconds(offset)
    if not all(math.isfinite(v) for v in (value, offset, beta)) or offset < 0 or beta < 0:
        raise ValueError("Finite event and nonnegative offset/discount required")
    return value * math.exp(-beta * offset)


def population_scores(timeline, N0, T, objective=None, start=0., end=None, terminal=True):
    """Integrate right-continuous counts; last record at a tied time wins.

    A zero-duration terminal boundary contributes no occupancy, but supplies the
    final population. Discount offsets are relative to this return's start.
    """
    objective = objective or Objective()
    T = _bounds(N0, T)
    start, end = seconds(start), T if end is None else seconds(end)
    if not 0 <= start <= end <= T:
        raise ValueError("Population return interval must lie within [0,T]")
    points = []
    for row in timeline:
        t = seconds(row["time"])
        h, z = row["humans"], row["zombies"]
        if not math.isfinite(t) or t < 0 or t > T or any(isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) or n < 0 or n != int(n) for n in (h, z)) or h + z > N0:
            raise ValueError("Invalid population timeline")
        if points and t < points[-1][0]:
            raise ValueError("Population timeline must be chronologically ordered")
        if points and t == points[-1][0]:
            points[-1] = (t, h, z)
        else:
            points.append((t, h, z))
    if not points or points[0][0] > start:
        raise ValueError("Population timeline must establish counts at return start")
    area = [0., 0.]
    last = points[0]
    for index, point in enumerate(points):
        if point[0] <= end:
            last = point
        lo = max(start, point[0])
        hi = min(end, points[index + 1][0] if index + 1 < len(points) else end)
        if hi <= lo:
            continue
        for j in range(2):
            area[j] += discount_event(discount_integral(point[j + 1] / (N0 * T), hi - lo, objective.beta), lo - start, objective.beta)
    bonus = [discount_event(objective.eta * last[j + 1] / N0, end - start, objective.beta)
             if terminal and end == T else 0. for j in range(2)]
    human, zombie = [area[j] + bonus[j] for j in range(2)]
    return {"C_H": human, "C_Z": zombie, "F_H": human - objective.q_human * zombie,
            "F_Z": zombie - objective.q_zombie * human, "human_integral": area[0],
            "zombie_integral": area[1], "human_terminal": bonus[0], "zombie_terminal": bonus[1],
            "final_humans": last[1], "final_zombies": last[2], "N0": N0, "T": T}


def integrate_population(timeline, N0, T, species, objective=None, start=0., end=None, terminal=True):
    if species not in ("Human", "Zombie"):
        raise ValueError("Unknown species")
    return population_scores(timeline, N0, T, objective, start, end, terminal)["F_H" if species == "Human" else "F_Z"]


def individual_return(start, end, N0, T, survived, objective=None, origin=None):
    objective = objective or Objective()
    T = _bounds(N0, T)
    start, end = seconds(start), seconds(end)
    origin = start if origin is None else seconds(origin)
    if not 0 <= origin <= start <= end <= T or survived and end != T:
        raise ValueError("Invalid individual controller interval or terminal survival")
    area = discount_event(discount_integral(1 / (N0 * T), end - start, objective.beta), start - origin, objective.beta)
    return area + (discount_event(objective.eta / N0, T - origin, objective.beta) if survived else 0.)


def semi_markov_gae(rewards, values, next_values, elapsed, terminated, gamma=None, lam=None, beta=0., tau=120.):
    """GAE along one controller/faction timeline, with physical-time traces.

    Optional gamma/lam are per-second bases, never per-action constants.
    Individual and faction terminal masks must be supplied separately.
    """
    n = len(rewards)
    if any(len(x) != n for x in (values, next_values, elapsed, terminated)):
        raise ValueError("GAE arrays must have equal length")
    if beta < 0 or not math.isfinite(beta) or tau <= 0 or not math.isfinite(tau):
        raise ValueError("Invalid GAE time scales")
    if gamma is not None and not 0 < gamma <= 1 or lam is not None and not 0 < lam <= 1:
        raise ValueError("Per-second gamma/lambda must lie in (0,1]")
    advantages, carry = [0.] * n, 0.
    for i in reversed(range(n)):
        dt = seconds(elapsed[i])
        if dt < 0 or not all(math.isfinite(float(v)) for v in (rewards[i], values[i], next_values[i], dt)):
            raise ValueError("GAE requires finite values and nonnegative elapsed times")
        discount = math.exp(-beta * dt) if gamma is None else gamma ** dt
        trace = math.exp(-dt / tau) if lam is None else lam ** dt
        live = 0. if terminated[i] else 1.
        delta = float(rewards[i]) + live * discount * float(next_values[i]) - float(values[i])
        carry = delta + live * discount * trace * carry
        advantages[i] = carry
    return advantages, [a + float(v) for a, v in zip(advantages, values)]


def mix_advantages(individual, team, alpha=.25, normalize=True):
    if len(individual) != len(team) or not 0 <= alpha <= 1:
        raise ValueError("Matched advantages and alpha in [0,1] required")
    mixed = [alpha * float(a) + (1 - alpha) * float(b) for a, b in zip(individual, team)]
    if any(not math.isfinite(a) for a in mixed):
        raise ValueError("Advantages must be finite")
    if normalize and mixed:
        mean = math.fsum(mixed) / len(mixed)
        variance = math.fsum((a - mean) ** 2 for a in mixed) / len(mixed)
        mixed = [(a - mean) / max(math.sqrt(variance), 1e-8) for a in mixed]
    return mixed
