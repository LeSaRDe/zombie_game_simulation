# Human and Zombie decision models

Task 3 adds two recurrent decision models and a training system to the existing simulator. Each actor sees its own local observations and private memory. Human actors share one set of parameters; Zombie actors share another. Roles determine available actions and are inputs to the model. A Doctor and a Warrior can therefore learn different behavior without separate networks.

The initial objective is **cohort survival, balanced with individual survival**. The implementation does not change infection, conversion, combat, roles, geometry, time, or other ontology rules. Existing utility, random and legacy PPO policies remain available. The code is in [`src/zombie_sim/marl`](../src/zombie_sim/marl), example recipes in [`training/task3`](../training/task3), and retained implementation/qualification records in `artifacts/task3` and `artifacts/task3-tests`.

Software correctness, learned competence and evidence of emergence are different claims. A short training run demonstrates that collection, optimization, export and replay work. It does not demonstrate that the actors outperform utility policies or have discovered cooperation. See [the qualification record](marl/QUALIFICATION.md) for measured results and limitations.

The [GPU and parallel training guide](marl/GPU_TRAINING_GUIDE.md) documents the isolated CUDA environment, measured hardware checks, moderate-study procedure, and current execution status. The [GPU qualification record](marl/GPU_QUALIFICATION.md) records the final build's passing CUDA supplement and CPU regressions, retained failures, and limits of the evidence. The original CPU qualification below remains a historical record of its declared build and scope.

## Start with a small local run

The provisioned CPU environment is `.venv-training/bin/python` (Python 3.12, PyTorch CPU). Set `PYTHONPATH=src` when running from the checkout. No GPU or cloud account is required. A separate installation can use the project's `learning` and `gui` extras.

```bash
export PYTHONPATH=src
export PYTHONDONTWRITEBYTECODE=1
.venv-training/bin/python -m zombie_sim.cli marl train training/task3/smoke.toml \
  --output artifacts/task3/my-smoke
```

Choose a new output directory. The smoke recipe uses six identities, a ten-second world and a soft target of 64 learning decisions. The collector finishes every started world; actual decisions can exceed the target. The result lists exported Human/Zombie actor directories, the latest training checkpoint, decisions by species, elapsed time and storage. The budget unit is total decisions from the currently learning faction, accumulated across alternating species updates. Opponent decisions are reported separately.

For the local-critic comparison, use `training/task3/ippo-smoke.toml`. IPPO uses complete-world Monte Carlo faction returns. Set `estimator="mc"` for MAPPO too when comparing critic information under an otherwise matched design. A MAPPO/GAE versus IPPO/MC comparison changes both critic information and estimator.

## Use an actor in an ordinary simulation

Start the GUI with the provisioned CPU training interpreter so that its service and spawned workers have PyTorch available:

```bash
ZOMBIE_SIM_PYTHON="$PWD/.venv-training/bin/python" ./simulate --workspace runs/marl gui
```

The launcher otherwise prefers `.runtimeenv`, which does not contain PyTorch on this machine. It reuses a service already running for the selected workspace; an interpreter change takes effect when that service is next started. The command above uses `runs/marl` for the demonstration workspace. See the [service guide](START_STOP_GUIDE.md) for normal shutdown and restart controls.

Train with `--install` to register the exported actors, or install one explicitly:

```bash
.venv-training/bin/python -m zombie_sim.cli marl install /absolute/path/to/human-actor \
  --label "Cohort survival · Human"
```

The command validates the saved model and returns a registry ID such as `marlHuman/<artifact-digest>`. Put that returned ID in the scenario's `human_model` field; use the Zombie artifact's ID for `zombie_model`. Existing per-agent `model_assignment` objects can also name these registered IDs and keep their own parameters. Conversion uses the scenario's Zombie assignment and starts fresh Zombie memory.

In the GUI, open **Configuration → Decision models → Install a trained recurrent actor**, enter its directory and optional display name, then choose **Install and select**. Validate the configuration before launching. Explicit per-agent assignments stay in Advanced JSON. The installed actor appears beside the existing utility/random choices. The entries labeled **untrained** use fixed random initial weights and are intended for pipeline checks.

This checkout also has two locally installed demonstration choices, **CPU smoke only · Human** and **CPU smoke only · Zombie**. Their [current training run](../artifacts/task3/implementation/final-pipeline-v2/report.json) includes export, continuation and evaluation checks. They demonstrate the workflow and have not been qualified for survival improvement. The local catalog and large artifacts are intentionally excluded from version control; another checkout should train or install its own artifacts.

Installed choices are recorded in `training/task3/catalog.json` relative to the launching workspace. `ZOMBIE_MARL_CATALOG` can specify an absolute catalog path for a service. The path is inherited by spawned workers. Catalog discovery loads neither PyTorch nor actor tensors; choosing an actor loads the optional dependency and validates artifact pins. Preserve the artifact directory after installing it. Changing its files does not silently create a new model version.

## What an actor computes

![Local decisions and centralized learning](marl/architecture.svg)

The encoder explicitly selects permitted fields. Bookkeeping IDs, model paths, utility scores, arbitrary metadata and unseen geometry are not neural features. Missing observations have presence masks. Fixed physical scales avoid fitting a normalizer to validation or held-out data.

| Block | Version 1 representation |
| --- | --- |
| Self | Species, role/capabilities, life/stamina, hunger/infection, inventory/reservations, effects/cooldowns, physical time, horizon and boundary information |
| Visible agents | Shared entity MLP; up to 64 records, relative geometry and publicly visible attributes |
| Environment | Up to 64 observed surface segments and 32 resource/remains records; no reconstructed hidden footprint corners |
| Signals | Up to 32 live records, allowed factual content, source/age/expiry information |
| Memory | 128-unit GRU plus a dated cache of up to 128 locally acquired records |
| Actions | Up to 128 typed neutral candidates; exact intent mapping and omission audit retained |

Entity embeddings use two-layer 128-unit MLPs and four-head self-query attention, with count/mean/max summaries. The merged local representation updates a 128-unit GRU. A candidate scorer combines this hidden state with candidate embeddings; padding is masked before the categorical distribution. Every living idle agent has a wait candidate. Sampling uses the supplied per-agent random stream.

The principal candidate generator has no tactical utility ranking. It offers all applicable ontology action kinds, 16 movement headings with durations 0.5/1/3 seconds, wait durations 0.5/1/3/5, rest durations 1/3/5, portable quantities 1 and the locally feasible maximum, and Engineer construction centers on a 0.5 m grid within reach. Construction uses the two legal orientations and lengths 2/4/6/8 m. It also offers factual signals and approaches to observed or dated coordinates. Action-kind stratification and balanced subsampling enforce the cap; omissions are recorded.

These choices discretize an otherwise richer action space. All 29 action names are representable; arbitrary trajectories, arbitrary quantities and every legal footprint are not. Version 1 also excludes deliberate same-species attacks, even in a scenario that enables intraspecies combat. It therefore does not explore every legal target/action combination. The engine remains authoritative: hidden occupancy or simultaneous competition can reject an observable proposal. Rejection, stochastic failure and successful completion are separate measurements.

`NeutralRandomModel` and `NeutralUtilityModel` are explicit comparison arms over this candidate space. The latter contains documented tactical scoring and is labeled **heuristic assisted**. Neither alters the principal learned actor. The historical utility/random models keep their original candidate semantics.

## What the critic learns

MAPPO uses a separate centralized critic for each species. It summarizes current global entities, counts, resources, active actions, infection clocks and a 16×16 spatial grid. A recurrent team state advances once per unique global boundary, not once per actor. The team head estimates remaining faction return. The individual head also uses detached focal history to estimate that controller's remaining individual return. Critic inputs never enter actor inference.

The IPPO alternative has a local recurrent critic. It predicts the same completed-world faction outcome from local information. It does not use a centralized bootstrap hidden behind a local interface.

There are two clocks in the rollout:

```mermaid
flowchart LR
  H[Human controller: decisions until death or conversion] --> I[Individual return ends]
  H --> F[Human faction return continues to world horizon]
  C[Conversion: persistent identity survives] --> Z[New Zombie controller, fresh memory]
  Z --> ZF[Zombie individual and faction credit]
```

For fixed initial population `N0` and declared horizon `T`, the cohort score is

`C_f = integral(N_f(t)/(N0*T), 0..T) + eta*N_f(T)/N0`.

The species objective is `F_f = C_f - q_f*C_opponent`. The individual score integrates the controller's same-species lifetime on the same `N0*T` scale, plus `eta/N0` only if it remains alive in that species through `T`. Infection alone does not end a Human controller; conversion does. An earlier Human action can receive later Human faction credit after its actor converts. The converted Zombie does not bootstrap the old Human's individual value.

Defaults are `alpha=.25` individual and `.75` faction, `eta=.5`, both opponent penalties zero, discount rate `beta=0`, and trace timescale `tau=120` seconds. Individual and faction advantages are combined in their original units, then normalized once. GAE uses elapsed physical time, including `exp(-dt/tau)`, rather than one discount step per callback. Population changes and terminal bonuses are counted once; subdividing a wait does not create outcome reward. Entropy regularization is an additional optimization term and must be reported separately.

Separate objective profiles are in `training/task3/objectives.json`: cohort survival, individual survival, team-only control, adversarial competition and Zombie growth. Zombie growth uses the current-species population objective and must also report survival of the original Zombies. Humans do not reproduce in this ontology.

## Collection, optimization and efficiency

![Reproducible preparation, training and evaluation](marl/pipeline.svg)

1. Freeze behavior weights, critic weights and the selected opponent for an episode.
2. Obtain a common frozen engine decision batch. Construct every observation/candidate set before submitting intents together.
3. Batch local neural computation by species while maintaining independent controller memory and random streams. Reuse the global critic embedding once per boundary.
4. Stream decision data, population changes and controller lifecycles to `rollout.sqlite`. The engine separately retains full `history.sqlite`, observations, events and restart state.
5. Stop launching worlds after the decision target is reached; drain every running world. Compute returns from the completed timelines.
6. Replay recurrent sequences with burn-in, masking padding and burn-in from actor loss. Keep incomplete sequence tails. Train the team target once per global boundary.
7. Apply PPO, save an immutable completed-update checkpoint, export actors and begin new worlds with the next frozen version.

Defaults use learning rate `3e-4`, PPO clip `.2`, up to four epochs, entropy coefficient `.01`, value coefficient `.5`, gradient norm `.5`, sequence length 32, burn-in 16 and minibatch size 256. The optimizer retains complete old categorical log probabilities and evaluates `KL(old || new)` across valid candidates; a mean above `.02` ends further epochs. A sampled-action likelihood difference is not substituted for full-distribution KL.

Sequence replay starts from the stored behavior hidden state and replays the available burn-in under current weights. This is the declared recurrent PPO approximation: a short burn-in does not reconstruct an arbitrarily long history under the updated network. Full-history comparisons belong in small controlled experiments before interpreting memory ablations.

CPU execution defaults to one environment worker and one tensor-library thread. `--env-workers 2` allows independent complete-world collection; frozen tensors are transported through artifacts. Keep environment workers, engine workers and BLAS/PyTorch threads from multiplying into oversubscription. GPU execution supports `--device cuda:0` with spawned environment workers. The isolated `.venv-training-gpu` environment has verified CUDA computation on this machine's RTX A5500; the unchanged eleven-case GPU supplement passed numerical, parallel-execution, and continuation checks. End-to-end throughput and learned competence remain separate measurements. See the [GPU guide](marl/GPU_TRAINING_GUIDE.md) for the current moderate-study results and host-device access requirements.

Local entity/candidate caps, minibatches, SQLite streaming and complete-world storage checks bound the working set. Complete worlds can exceed the nominal decision budget, but must not require materializing the entire episode as one neural tensor. Full histories are retained. Inspect wall time, decisions/second, simulated seconds, bytes/decision, free disk and actual worker count before increasing population, horizon or concurrency.

The retained [local worker profile](../artifacts/task3/implementation/worker-profile-final/report.md) compares one, two and four workers at the same requested 64-decision target. Actual work differed because worlds drain completely. Four workers exhausted this tiny target in the first Human update; the Zombie export remained untrained. Inspect `decisions_by_species` and each artifact's training status, and allocate enough updates to cover both factions. These single measurements support a conservative one-worker default, not a general scaling claim.

## Prepare tasks and choose hyperparameters

```bash
.venv-training/bin/python -m zombie_sim.cli marl prepare \
  --stage 0 --output artifacts/task3/my-splits
```

Preparation creates open, scarce-resource, infection and barrier task families. Training, validation and test have distinct seeds **and distinct layout/task identities**. Partition files are separate; a manifest records content hashes and namespaces. Stage 0 is six identities/30 seconds, stage 1 is 16/120, stage 2 is 32/600, and stage 3 is 128/1800. These are starting distributions, not a claim that every generated task is sufficiently difficult or discriminating. Inspect actual placement and task outcomes before a scientific study.

Add `splits="path/to/manifest.json"` alongside `scenario` and `[marl]` in a training recipe to sample the training partition. Training samples the declared curriculum; it does not promote stages automatically. For an explicit promotion decision, call `curriculum_promotion(current, candidate, minimum_improvement=..., tolerance=..., required_actions=..., required_roles=...)` with validation summaries and prespecified requirements, record its decision/reasons, and prepare a new declared curriculum. The helper's permissive defaults require non-regression but no positive gain or action/role exposure; supply those thresholds for a study. Training score alone is not promotion evidence.

Tuning is a separate, explicitly budgeted command:

```bash
.venv-training/bin/python -m zombie_sim.cli marl tune training/task3/smoke.toml \
  --splits artifacts/task3/my-splits/manifest.json \
  --output artifacts/task3/my-search --decisions 1000 \
  --training-seeds 71,72,73
```

The example is a small procedural pilot, not the full proposed scientific allocation. The grid has four combinations of learning rate `{1e-4,3e-4}` and clip `{.1,.2}`. `--fixed` preregisters one configuration instead. Every configuration gets the same declared initialization seeds and decision target, with completed-world overshoot recorded. No automatic retry discards an inconvenient failure.

`--total-budget` sets the search-wide admission budget in learning decisions. A new trial starts only when the remaining budget covers its entire declared decision target; it is never shortened to squeeze in another candidate. Completing already-started worlds may still overshoot the target, and that excess is charged before considering another trial. Allow room for measured overshoot when planning a complete grid. Validation/baseline execution has separately reported cost and is not counted as learning decisions. `--resume` continues the same frozen search recipe and retains completed trials, failed attempts and charged cost. It does not rerun completed trials or silently enlarge the budget.

Each focal species is validated against the same declared opponent. The initial executable tuning recipe uses the fixed utility opponent, explicitly recorded as a one-cell mixture. Broader latest/historical/independently trained mixtures can be assessed through `cross_play` and `aggregate`; changing that mixture is a new declared study condition. Training's opponent league uses 50% latest, 30% historical and 20% utility, or 80% latest/20% utility before an archive exists. It keeps immutable, spaced historical snapshots; held-out outcomes cannot guide retention.

Selection first fixes the strongest declared baseline using validation. Candidate scores average within each family/opponent cell, then give families equal weight and opponents their declared weights. A candidate must stay within `.05` of the same baseline's initial-identity survival fraction. Ties use configuration ID and earlier checkpoint. The deployment checkpoint comes from the first declared training replicate, not the luckiest replicate. All replicates remain available for statistical analysis.

## Evaluate and analyze

For an ordinary development smoke evaluation:

```bash
.venv-training/bin/python -m zombie_sim.cli marl evaluate \
  --human /absolute/path/to/human-actor --zombie /absolute/path/to/zombie-actor \
  --scenario training/task3/tiny_scenario.toml --seeds 40000,40001,40002 \
  --output artifacts/task3/my-evaluation
```

For declared validation, supply `--splits .../manifest.json --partition validation`. For sealed tests, supply `--partition test --selection .../selection.json`; the frozen selection must match the split and actor artifacts. Neither training nor tuning may use sealed scenarios. Errors, failed episodes, histories, policy manifests and raw outcome hashes are retained. Reusing a development task under a new seed does not make it an unseen layout.

Reports distinguish current biological populations, initial identity cohorts and controller episodes. They retain integrated/final population fractions, initial same-species survival seconds, conversions/deaths, actions, durations, rejection/outcome categories, role exposure, truncation and resource cost. `cross_play` evaluates every declared Human/Zombie policy pair on the same case list. A common world seed does not force different policies to consume identical stochastic events.

`paired_interval` resamples independent training-seed blocks and scenario-world blocks. It supports crossed worlds shared across replicates and nested worlds sampled separately, plus explicit resampling indices for reproducibility. Families have equal weight. It reports interpolated bootstrap intervals, a conservative training-seed t calibration, per-seed results and an interquartile mean. Agents within one world are not independent experimental samples.

The proposed capability gate requires cohort improvement at least `.05`, a calibrated paired 95% lower bound above zero, and no more than `.05` decline in initial-identity survival. Passing software tests does not satisfy that gate. Freeze sample sizes after pilot variance and before sealed evaluation.

## Measure grouping without rewarding grouping

```bash
.venv-training/bin/python -m zombie_sim.cli marl groups /path/to/history.sqlite \
  --output artifacts/task3/groups.json
```

The default measurement samples each second, connects same-species living agents within 10 m, and tracks components of at least three members for at least ten seconds. Matching uses Jaccard overlap at least `.5` and deterministic ties, with split/merge annotations. Samples from time 0 through 10 span ten seconds. Missing sample intervals break continuity. Reports include role entropy; a descriptive role-label permutation preserves spatial cells and species composition.

Repeat radius/duration at 5/10/20 to inspect sensitivity and chaining artifacts. `interaction_summary` separates event kinds and outcomes for transfer, treatment, first aid, repairs, rallies and signals. Inspect actual completed effects before interpreting a spatial group as useful cooperation. Shared attraction to a supply pile is an alternative explanation.

Development evaluations support `--no-signals` and `--no-memory`. Signal removal suppresses received signal information before live features, dated cache and candidate construction from the beginning of an episode. Actors can still emit signals and screams; this is a received-information ablation, not a communication-disabled world. Memory removal clears recurrent state and dated memory. Role/capability changes require legal scenario/intervention comparisons and change mechanics, so they are a different causal condition. Artifact inference overrides are explicitly recorded. Sealed ablations require their own frozen selection recipe.

## Save, load and keep learning

Actor export directories contain a JSON manifest and tensor-only weights. The manifest pins species, architecture, encoders, candidate representation, memory schema, inference parameters, source dependencies and weight/tensor checksums. Runtime manifests also report explicit evaluation overrides. Changed weights or incompatible encoders are rejected; paths do not silently redefine an installed identity.

Training checkpoints contain both actors, both critics, optimizer states, initialization/sampling/random states, opponent league, counters, configuration/scenario identities and source hashes. They represent a **completed optimizer update after complete worlds**. Continue with a larger total target:

```bash
.venv-training/bin/python -m zombie_sim.cli marl train training/task3/smoke.toml \
  --output artifacts/task3/my-smoke --resume /path/to/checkpoints/update-directory \
  --decisions 256
```

The target is cumulative. Exact resume requires the same supported execution profile and pinned sources, configuration and scenarios; increasing the total decision target is allowed. Failed/interrupted attempt directories are preserved. Restart from the last completed update repeats subsequent collection under the restored random state. Mid-world optimizer checkpoints are not implemented; the ordinary simulator's checkpoint remains available for fixed-policy simulation recovery.

Ordinary GUI or CLI simulations use **fixed actor weights**. They evolve the world and each agent's private memory, but do not silently train. To evolve model behavior, continue the training pipeline, validate the new checkpoint, and install its new artifact ID. Arbitrary old simulation histories are not fresh on-policy PPO data. A future offline-learning or imitation workflow would need a separately specified objective and validation.

Normal runtime checkpoints preserve the learned model's private memory and supplied random streams. Existing runtime-v2 checkpoints pin the entire executable build: changing this checkout does not automatically make an older runtime checkpoint compatible. Retain its original runtime or use an explicitly verified migration.

Training histories also record the actual immutable behavior-model assignment. Recovery of such a world needs the matching behavior artifacts and catalog entries, not just the most recent exported actor. Preserve the run's behavior directories and its `ZOMBIE_MARL_CATALOG` file when relocating an experiment; artifact paths must still resolve on the destination machine.

## Code map

| Module | Responsibility |
| --- | --- |
| `candidates.py`, `encoding.py` | Neutral typed action proposals, local/global field allowlists, masks, caps, dated memory |
| `networks.py`, `model.py` | Recurrent actors/critics, deployment wrapper, save/load and artifact verification |
| `rewards.py`, `trajectories.py` | Physical-time objectives, distinct lifecycles, durable rollout tables |
| `collector.py` | Frozen complete-world simulation, decisions, histories and measurements |
| `optimization.py`, `trainer.py` | Recurrent replay, PPO/critic updates and alternating training orchestration |
| `checkpoint.py`, `league.py` | Exact completed-update continuation and immutable opponent archive |
| `experiments.py`, `tuning.py` | Split preparation, access guards, curriculum and validation-only selection |
| `evaluation.py`, `statistics.py`, `emergence.py` | Frozen evaluation, cross-play, uncertainty and descriptive grouping |
| `resources.py` | CPU/storage preflight, bounded-buffer checks and measured resource reporting |
| `registration.py`, `cli.py` | Lazy model catalog, artifact installation and commands |

The independent Task 3 suite was authored and semantically frozen before these modules were implemented. Model developers did not inspect its contents during implementation. Qualification starts only after a production freeze; failures and subsequent fixes are retained. The detailed result ledger and actual supported scope belong in [QUALIFICATION.md](marl/QUALIFICATION.md).
