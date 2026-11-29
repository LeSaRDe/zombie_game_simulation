# Zombie Game Simulation Framework

An ontology-driven, continuous-time simulation of humans and zombies, with
interchangeable decision models, durable experiment history, a local graphical
workspace, and a runnable recurrent PPO training example.

Task 3 adds separate recurrent Human/Zombie actors, physical-time multi-agent
training, immutable actor installation, and validation-only model selection.
Start with the **[decision-model guide](docs/MARL.md)** for diagrams, runnable
CPU recipes, GUI selection, evaluation and continued learning.

The implementation follows `ontology/zombie_game_ontology_v0.1.md`, its formal
OWL/SHACL package, and the two TASK 2 implementation-plan documents in `prompts/`.
The supplied acceptance suite is connected to the real engine, application and
browser through a versioned adapter. Current testing evidence and approved
fixture corrections are recorded in [the refinement report](docs/TESTING_REFINEMENT.md).

For modeling and framework development, start with the **[OOP architecture guide](docs/ARCHITECTURE.md)**,
the **[interactive diagram atlas](docs/architecture/index.html)**, and the
[searchable code index](docs/architecture/code-index.html). The
[deeper OOP implementation guide](docs/DEEP_OOP_REFACTOR.md) explains ownership,
compatibility and current verification. The [earlier refactor report](docs/OOP_REFACTOR.md)
remains available as historical evidence.
Run `PYTHONPATH=src .runtimeenv/bin/python examples/oop_custom_model.py` for a complete
example of a typed custom policy, a scenario builder, and a research measurement.

The **[whole-project UML class atlas](docs/classes/index.html)** shows inheritance,
composition, attributes and methods, with [a reading guide](docs/CLASS_DIAGRAM.md)
and downloadable SVG/DOT diagrams for every subsystem.

The approved **[P1–P7 redesign](docs/DEEP_OOP_REFACTOR_PROPOSAL.md)** introduces typed
agent states and roles, all 29 action handlers, isolated rule planning, and atomic
state/runtime/history commits through storage ports. The class atlas describes the
actual implementation. Read the [extension migration guide](docs/DEEP_OOP_EXTENSION_MIGRATION.md)
and [ontology-to-code map](docs/ONTOLOGY_IMPLEMENTATION_MAP.md) when evolving the framework.
The [earlier P1–P7 qualification](artifacts/deep-oop-refactor/verification.json) records
544 passing acceptance cases, including the full 1,000-agent/1,800-second baseline,
plus architecture, continuation and ontology checks. The implementation guide
documents measured runtime and memory costs, including expensive full-run exports.

The subsequent [I28–I31 responsiveness report](docs/RESPONSIVENESS_FIXES.md)
documents safe cancellation of unpublished work, faster dense-world execution,
independent command/display loading, and replay under slow reads. It includes
fresh verification evidence and the remaining custom-model/checkpoint limits;
the earlier qualification remains preserved separately.

## Start a simulation

Start with the [friendly user guide](docs/USER_GUIDE.md): a screenshot walkthrough,
settings, all five views, saving, termination, service shutdown and terminal
commands. For the guided **Small · 20 agents** example, open the GUI with:

```bash
./simulate gui
```

For the numbered launcher menu on Linux, run:

```bash
./simulate
```

The numbered menu can start a small or baseline run, open the GUI, pause, resume,
save and stop, terminate without another checkpoint, or shut down everything.
It selects the existing Python environment automatically. Its default workspace
is `runs/launcher` and its GUI address is `http://127.0.0.1:8767`, separate from a
manually started workspace. Leaving the menu keeps simulations running. Shutdown
prints progress while saving or terminating active runs, cancelling analysis work
and verifying worker/service exit. See the
[shutdown and retry instructions](docs/USER_GUIDE.md#close-everything-and-return-later).

Direct commands are also available:

```bash
./simulate start                 # configs/small.toml: 24 agents, plus GUI
./simulate list                  # Show run numbers and IDs
./simulate stop 1                # Save and stop the listed run
./simulate resume 1              # Continue a saved or paused run
./simulate terminate 1           # End an active run without another checkpoint
./simulate shutdown              # Save active runs, then stop the web service
./simulate shutdown --terminate  # End active runs without another save, then stop the service
```

For complete GUI, web-service and terminal startup/shutdown instructions, see the
[start and stop guide](docs/START_STOP_GUIDE.md), including pause, save, termination
without an extra checkpoint, service restart and recovery.

Python 3.12 or later is required. The core simulator uses the Python standard
library. Install optional dependencies for the features you use:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[gui,ontology,analysis]'
zombie-sim validate configs/small.toml --preview
zombie-sim run configs/small.toml --output runs/example --until 30
zombie-sim inspect runs/example
zombie-sim replay runs/example --time 15 --output runs/example/replay.json
zombie-sim resume runs/example --until 120
```

Use a fresh output directory for each new run. Resuming preserves the run identity;
branching creates a new one. `--backend sqlite` selects the database live-state
backend; memory mode still writes complete durable history. `--workers 2` enables
the process pool without changing the semantic scenario fingerprint.

`configs/baseline.toml` imports the ontology's 1,000-agent, 1,800-second scenario.
Its constrained relocation placement approximation was explicitly approved on
2026-11-25. Every run records the sampler, approval and placement statistics; successful
initialization enforces the spacing and geometry checks. This sampler does not claim the exact conditioned joint
distribution. Exact joint rejection remains available as `placement.sampler =
"exact"`; no initialization mode silently reduces population or relaxes geometry.

## Open the graphical workspace

```bash
zombie-sim gui --experiments-dir runs/workspace --port 8765
```

Open **http://127.0.0.1:8765**. The workspace provides scenario editing and preview,
run controls, a pan/zoom map, agent inspection, population charts, fixed and dynamic
cohorts, event history, recorded observations, replay, interventions and exports.
Simulation workers run independently of browser rendering. Assets are local; the
viewer does not require a CDN. See [the GUI guide](docs/GUI.md) for the complete
workflow and validation boundaries.

The source tree includes a built viewer. To rebuild it after editing TypeScript:

```bash
cd gui
pnpm install --frozen-lockfile
pnpm run build
```

## Use the Python API

```python
from zombie_sim import Simulation

with Simulation("configs/small.toml", history_path="runs/api/run.sqlite") as sim:
    sim.advance_until(10, return_snapshot=False)
    state = sim.snapshot()
    observation = sim.observe(next(iter(state["agents"])))
    checkpoint = sim.checkpoint("runs/api/checkpoint.json")

with Simulation.restore(checkpoint) as resumed:
    resumed.advance_until(20)
```

Semantic time accepts exact rational strings such as `"1/3"`. Observations contain
local sensed information and received signals. Policies receive private per-agent
memory separately; they cannot write world state. Use `decision_mode="scripted"`
and `submit_intents(...)` for experiments with externally supplied actions.

## Train and evaluate a policy

Use Python 3.12 with a compatible PyTorch build for the documented CPU recipe:

```bash
python -m pip install -e '.[learning]'
zombie-sim train training/smoke.toml --output artifacts/training/example
```

The implementation includes Gymnasium and PettingZoo AEC adapters, variable
duration rewards, imitation learning, recurrent PPO, checkpoint loading and
separate training/validation/held-out seeds. A smoke-trained artifact demonstrates
execution and reproducibility; it does not establish convergence or superiority.
See [training](docs/TRAINING.md) and [decision models](docs/MODELS.md).

## Implementation and evidence

- [Ontology mapping](docs/ONTOLOGY_MAPPING.md): profiles, roles, all 29 action
  contracts, initialization, geometry and RDF export.
- [Storage](docs/STORAGE.md): transactional live stores, ledger, replay and recovery.
- [Implementation and validation](docs/IMPLEMENTATION.md): architecture, measured
  checks, reproducible commands and remaining practical limits.
- [Plan provenance maintenance](ontology/formal_v0.1/provenance_refresh.json): the
  D8 metadata refresh and location of the preserved original validation evidence.

`implementation_checks/` contains independent checks written from the ontology
during implementation. It is separate from the supplied acceptance suite. These
checks and recorded smoke runs are evidence for the exercised paths, not a claim
that all possible simulations or the full acceptance suite have passed.
