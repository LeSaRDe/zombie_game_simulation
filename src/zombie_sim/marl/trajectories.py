"""Disk-backed complete-world trajectories with distinct controller/faction clocks.

Large observations and candidate maps are never accumulated into an episode-sized
Python list. SQLite pages are bounded; all payload reads used by the learner are
limited to a recurrent sequence or a small focal-agent batch.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import sqlite3


def number(value):
    return float(Fraction(str(value)))


def stable_seed(seed, *parts):
    payload = json.dumps([int(seed), *parts], sort_keys=True, separators=(",", ":"))
    return int.from_bytes(hashlib.sha256(payload.encode()).digest()[:8], "big") % (2**63 - 1)


def dumps(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class ControllerKey:
    run_id: str
    agent_id: str
    generation: int
    species: str
    policy_version: str

    def encode(self):
        return dumps(asdict(self))


@dataclass
class EpisodeRollout:
    path: str
    history_path: str
    metrics: dict
    sha256: str | None = None

    def to_record(self):
        return asdict(self)

    @classmethod
    def from_record(cls, record):
        return cls(**record)

    def open(self, read_only=True):
        return RolloutStore(self.path, read_only=read_only)

    def pin(self, *, commit=False):
        digest = hashlib.sha256()
        with Path(self.path).open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        self.sha256 = digest.hexdigest()
        if commit:
            from ._io import write_json
            write_json(Path(self.path).with_name("rollout-commit.json"), {"schema": "zombie-marl/rollout-commit-v1",
                       "sha256": self.sha256, "file": Path(self.path).name, "status": "complete"})
        return self.sha256

    def verify(self):
        if self.sha256 is None:
            raise ValueError("Rollout shard has no committed checksum")
        expected = self.sha256
        actual = self.pin()
        self.sha256 = expected
        if actual != expected:
            raise ValueError("Rollout shard checksum mismatch")


class RolloutStore:
    """Append/close transitions on disk; one pending action per controller lives in RAM."""

    def __init__(self, path, *, read_only=False):
        self.path = str(Path(path).resolve())
        self.read_only = read_only
        if read_only:
            self.connection = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        else:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA cache_size=-8192")
        self.connection.execute("PRAGMA temp_store=FILE")
        if not read_only:
            self.connection.execute("PRAGMA journal_mode=WAL")
            self.connection.execute("PRAGMA synchronous=FULL")
            self.connection.executescript("""
                CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS controllers(
                    key TEXT PRIMARY KEY,agent TEXT,species TEXT,generation INTEGER,
                    policy_version TEXT,start REAL,end REAL,reason TEXT);
                CREATE TABLE IF NOT EXISTS decisions(
                    id INTEGER PRIMARY KEY,controller TEXT,species TEXT,time REAL,boundary INTEGER,
                    data TEXT NOT NULL,end REAL,terminal INTEGER DEFAULT 0,
                    individual_value REAL DEFAULT 0,team_value REAL DEFAULT 0,
                    individual_reward REAL,individual_return REAL,team_return REAL,
                    individual_advantage REAL,team_advantage REAL,advantage REAL,
                    FOREIGN KEY(controller) REFERENCES controllers(key));
                CREATE INDEX IF NOT EXISTS decision_controller ON decisions(controller,id);
                CREATE INDEX IF NOT EXISTS decision_boundary ON decisions(boundary,species);
                CREATE INDEX IF NOT EXISTS decision_species ON decisions(species,id);
                CREATE TABLE IF NOT EXISTS boundaries(
                    id INTEGER PRIMARY KEY,time REAL,data TEXT NOT NULL,
                    human_value REAL,zombie_value REAL,elapsed REAL DEFAULT 0,terminal INTEGER DEFAULT 0,
                    human_reward REAL,zombie_reward REAL,human_return REAL,zombie_return REAL,
                    human_advantage REAL,zombie_advantage REAL);
                CREATE TABLE IF NOT EXISTS population(
                    time REAL PRIMARY KEY,humans INTEGER,zombies INTEGER,healthy INTEGER,infected INTEGER);
                CREATE TABLE IF NOT EXISTS policy_decisions(
                    id INTEGER PRIMARY KEY,time REAL,agent TEXT,controller TEXT,data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS sequences(
                    id INTEGER PRIMARY KEY,kind TEXT,species TEXT,controller TEXT,start INTEGER,stop INTEGER,burn_start INTEGER);
            """)

    def set_meta(self, key, value):
        self.connection.execute("INSERT OR REPLACE INTO metadata VALUES (?,?)", (key, dumps(value)))

    def get_meta(self, key, default=None):
        row = self.connection.execute("SELECT value FROM metadata WHERE key=?", (key,)).fetchone()
        return default if row is None else json.loads(row[0])

    def add_controller(self, key, start):
        encoded = key.encode()
        self.connection.execute("INSERT INTO controllers VALUES(?,?,?,?,?,?,NULL,NULL)",
                                (encoded, key.agent_id, key.species, key.generation, key.policy_version, start))
        return encoded

    def end_controller(self, key, at, reason):
        self.connection.execute("UPDATE controllers SET end=?,reason=? WHERE key=?", (at, reason, key))

    def population(self, at, agents):
        counts = {"humans": 0, "zombies": 0, "healthy": 0, "infected": 0}
        for agent in agents.values():
            if agent["life"] <= 0:
                continue
            if agent["type"] == "Human":
                counts["humans"] += 1
                counts["infected" if agent.get("infection_episode") else "healthy"] += 1
            else:
                counts["zombies"] += 1
        self.connection.execute("INSERT OR REPLACE INTO population VALUES(?,?,?,?,?)",
                                (at, counts["humans"], counts["zombies"], counts["healthy"], counts["infected"]))
        return counts

    def add_boundary(self, at, data, values):
        cursor = self.connection.execute(
            "INSERT INTO boundaries(time,data,human_value,zombie_value) VALUES(?,?,?,?)",
            (at, dumps(data), values.get("Human", 0.), values.get("Zombie", 0.)))
        return cursor.lastrowid

    def add_decision(self, controller, species, at, boundary, data, individual_value=0., team_value=0.):
        cursor = self.connection.execute(
            "INSERT INTO decisions(controller,species,time,boundary,data,individual_value,team_value) VALUES(?,?,?,?,?,?,?)",
            (controller, species, at, boundary, dumps(data), individual_value, team_value))
        return cursor.lastrowid

    def end_decision(self, identifier, at, *, terminal=False):
        self.connection.execute("UPDATE decisions SET end=?,terminal=? WHERE id=?", (at, int(terminal), identifier))

    def record_policy(self, at, agent, controller, data):
        self.connection.execute("INSERT INTO policy_decisions(time,agent,controller,data) VALUES(?,?,?,?)",
                                (at, agent, controller, dumps(data)))

    def rows(self, sql, arguments=()):
        yield from self.connection.execute(sql, arguments)

    def flush(self):
        self.connection.commit()

    def close(self):
        if not self.read_only:
            self.connection.commit()
            self.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def interval_population_reward(self, start, end, species, n0, horizon, objective):
        """Integrate event-offset-discounted rates without loading a population ledger."""
        previous = self.connection.execute(
            "SELECT * FROM population WHERE time<=? ORDER BY time DESC LIMIT 1", (start,)).fetchone()
        if previous is None or end <= start:
            return 0.
        current = start
        result = 0.
        q = objective.q_human if species == "Human" else objective.q_zombie
        own, other = ("humans", "zombies") if species == "Human" else ("zombies", "humans")
        for following in self.rows("SELECT * FROM population WHERE time>? AND time<? ORDER BY time", (start, end)):
            rate = (previous[own] - q * previous[other]) / (n0 * horizon)
            result += math.exp(-objective.beta * (current - start)) * discounted_rate(rate, following["time"] - current, objective.beta)
            previous, current = following, following["time"]
        rate = (previous[own] - q * previous[other]) / (n0 * horizon)
        return result + math.exp(-objective.beta * (current - start)) * discounted_rate(rate, end - current, objective.beta)

    def prepare_returns(self, objective, *, estimator="gae", algorithm="mappo", sequence_length=32, burn_in=16):
        """Finalize complete episodes. Team returns remain in the original faction."""
        if self.get_meta("status") != "complete":
            raise ValueError("PPO updates require a completed finite-world episode")
        n0, horizon = self.get_meta("n0"), self.get_meta("horizon")
        final = self.connection.execute("SELECT * FROM population ORDER BY time DESC LIMIT 1").fetchone()
        terminal_boundary = self.connection.execute("SELECT MAX(id) FROM boundaries").fetchone()[0]
        next_time = self.get_meta("end_time")
        for species, prefix, own, other, q in (
            ("Human", "human", "humans", "zombies", objective.q_human),
            ("Zombie", "zombie", "zombies", "humans", objective.q_zombie)):
            next_value = next_advantage = next_return = 0.
            next_time = self.get_meta("end_time")
            for row in self.rows("SELECT id,time,human_value,zombie_value FROM boundaries ORDER BY id DESC"):
                terminal = row["id"] == terminal_boundary
                dt = next_time - row["time"]
                reward = (objective.eta * (final[own] - q * final[other]) / n0 if terminal else
                          self.interval_population_reward(row["time"], next_time, species, n0, horizon, objective))
                discount = math.exp(-objective.beta * dt)
                value = row[prefix + "_value"]
                mc = reward + (0. if terminal else discount * next_return)
                delta = reward + (0. if terminal else discount * next_value) - value
                advantage = delta + (0. if terminal else discount * math.exp(-dt / objective.tau) * next_advantage)
                if estimator == "mc" or algorithm == "ippo":
                    advantage = mc - value
                self.connection.execute(
                    f"UPDATE boundaries SET elapsed=?,terminal=?,{prefix}_reward=?,{prefix}_return=?,{prefix}_advantage=? WHERE id=?",
                    (dt, int(terminal), reward, mc if estimator == "mc" or algorithm == "ippo" else advantage + value, advantage, row["id"]))
                next_value, next_advantage, next_return, next_time = value, advantage, mc, row["time"]
        for controller in self.rows("SELECT * FROM controllers ORDER BY key"):
            next_value = next_advantage = next_return = 0.
            for row in self.rows("SELECT * FROM decisions WHERE controller=? ORDER BY id DESC", (controller["key"],)):
                if row["end"] is None:
                    raise ValueError("A complete episode contains an unclosed controller transition")
                dt = row["end"] - row["time"]
                terminal = bool(row["terminal"])
                reward = discounted_rate(1. / (n0 * horizon), dt, objective.beta)
                if terminal and controller["reason"] == "horizon":
                    reward += math.exp(-objective.beta * dt) * objective.eta / n0
                discount = math.exp(-objective.beta * dt)
                value = row["individual_value"]
                mc = reward + (0. if terminal else discount * next_return)
                delta = reward + (0. if terminal else discount * next_value) - value
                advantage = delta + (0. if terminal else discount * math.exp(-dt / objective.tau) * next_advantage)
                if estimator == "mc" or algorithm == "ippo":
                    advantage = mc - value
                prefix = "human" if row["species"] == "Human" else "zombie"
                team = self.connection.execute(f"SELECT {prefix}_return,{prefix}_advantage FROM boundaries WHERE id=?", (row["boundary"],)).fetchone()
                team_return = team[0]
                team_advantage = team_return - row["team_value"] if algorithm == "ippo" else team[1]
                mixed = objective.alpha * advantage + (1. - objective.alpha) * team_advantage
                self.connection.execute(
                    "UPDATE decisions SET individual_reward=?,individual_return=?,team_return=?,individual_advantage=?,team_advantage=?,advantage=? WHERE id=?",
                    (reward, mc if estimator == "mc" or algorithm == "ippo" else advantage + value, team_return,
                     advantage, team_advantage, mixed, row["id"]))
                next_value, next_advantage, next_return = value, advantage, mc
        self.connection.execute("DELETE FROM sequences")
        for controller in self.rows("SELECT key,species FROM controllers ORDER BY key"):
            self._index_sequences("actor", controller["species"], controller["key"],
                                  "SELECT id FROM decisions WHERE controller=? ORDER BY id", (controller["key"],), sequence_length, burn_in)
        for species in ("Human", "Zombie"):
            self._index_sequences("team", species, "", "SELECT id FROM boundaries ORDER BY id", (), sequence_length, burn_in)
        self.flush()

    def _index_sequences(self, kind, species, controller, query, arguments, length, burn):
        # Only small integer positions are held; observation payloads remain on disk.
        previous = []
        block = []
        for row in self.rows(query, arguments):
            block.append(row[0])
            if len(block) == length:
                self.connection.execute("INSERT INTO sequences(kind,species,controller,start,stop,burn_start) VALUES(?,?,?,?,?,?)",
                                        (kind, species, controller, block[0], block[-1], (previous or block)[0]))
                previous = (previous + block)[-burn:] if burn else []
                block = []
        if block:
            self.connection.execute("INSERT INTO sequences(kind,species,controller,start,stop,burn_start) VALUES(?,?,?,?,?,?)",
                                    (kind, species, controller, block[0], block[-1], (previous or block)[0]))

    def sequence_rows(self, sequence):
        if sequence["kind"] == "team":
            query, arguments = "SELECT * FROM boundaries WHERE id>=? AND id<=? ORDER BY id", (sequence["burn_start"], sequence["stop"])
        else:
            query, arguments = "SELECT * FROM decisions WHERE controller=? AND id>=? AND id<=? ORDER BY id", (sequence["controller"], sequence["burn_start"], sequence["stop"])
        return [dict(row) for row in self.rows(query, arguments)]


def discounted_rate(rate, duration, beta=0.):
    if duration < 0 or beta < 0:
        raise ValueError("Duration and discount rate must be nonnegative")
    return rate * duration if beta == 0 else rate * -math.expm1(-beta * duration) / beta


def advantage_statistics(episodes, species):
    count, total, squares = 0, 0., 0.
    for episode in episodes:
        with episode.open() as store:
            row = store.connection.execute("SELECT COUNT(*),SUM(advantage),SUM(advantage*advantage) FROM decisions WHERE species=?", (species,)).fetchone()
            count += row[0]
            total += row[1] or 0.
            squares += row[2] or 0.
    mean = total / count if count else 0.
    variance = max(0., squares / count - mean * mean) if count else 0.
    return {"count": count, "mean": mean, "std": max(math.sqrt(variance), 1e-8)}
