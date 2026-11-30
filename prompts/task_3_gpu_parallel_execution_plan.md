# Task 3: first GPU and parallel training study

Status: approved by the user, November 29, 2026; execution resumed at the user’s request on November 29, 2026. The earlier pause is documented in [the durable resume handoff](task_3_gpu_resume_handoff.md). The user explicitly authorized the isolated CUDA installation, scoped fixes, GPU and parallel training, testing, evaluation, and comprehensive guide. The original proposal and master-plan hashes are retained in `artifacts/task3/gpu-study-v1/authorization.json`. This plan addresses the current step in [the master plan](zombie_game_plans.md), lines 66–73.

## Objective and scope

Train and deliver the first non-trivial Human and Zombie actors while demonstrating a reproducible local pipeline for GPU training, parallel simulation, validation, sealed testing, checkpoint continuation, and deployment. The primary objective remains cohort survival with individual survival weight `alpha=.25` and terminal weight `eta=.5`.

Pipeline correctness, successful optimization, and learned superiority are separate results. This first study will use one initialization seed and modest evaluation replication. It will report survival outcomes descriptively; it cannot establish convergence, robust superiority, or emergent cooperation.

## Verified machine and environment

Read-only inspection was made against checkout `a42ec0c96e3085c8f52c09f3c16492c7d948113b`, with the user's master-plan update as the only pre-existing working-tree change.

| Observation | Evidence and implication |
| --- | --- |
| NVIDIA RTX A5500 Laptop GPU, Ampere, 16,384 MiB VRAM | Host `nvidia-smi -q` succeeds; driver `580.178.04`; approximately 13,849 MiB free at inspection. The GPU also drives the desktop, so memory availability varies. |
| GPU is hidden from the restricted execution sandbox | Sandboxed `nvidia-smi` fails and device nodes are absent; the same host diagnostic outside the sandbox succeeds. The earlier failure was not evidence of a broken driver. GPU commands need host device access. |
| Actual CUDA computation works | An already-installed Python 3.12.4 / PyTorch `2.4.0+cu121` environment executed a CUDA matrix forward pass and backward pass, synchronized, and returned finite loss and gradients on `cuda:0`; compute capability is 8.6. This was a hardware diagnostic, not model training. |
| Project training environment is CPU-only | `.venv-training` has Python 3.12.3 / PyTorch `2.5.1+cpu`; CUDA is unavailable in that environment even with working hardware. |
| Other inspected environments do not meet the project combination | Python 3.11 has PyTorch `2.5.1+cu118` but the project requires Python >=3.12; Python 3.12 has PyTorch 2.4.0 but the project requires PyTorch >=2.5; the inspected Python 3.13 environment has CPU-only PyTorch. |
| Local capacity | 24 logical CPUs, approximately 123 GiB RAM and 393 GiB free workspace storage at inspection. These are available host resources, not exclusive allocations. |

No driver replacement, system CUDA toolkit, reboot, cloud resource, or GPU purchase is proposed. The existing driver already executes CUDA kernels. NVIDIA documents backward compatibility with CUDA 12.x applications on newer drivers. [NVIDIA compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html).

## Installation requiring approval

Create an isolated Python 3.12 environment at `.venv-training-gpu`. Install the official PyTorch `2.5.1` CUDA 12.4 wheel and its required NVIDIA runtime packages. This matches the qualified CPU PyTorch release while changing its execution backend. Official installation source: [PyTorch previous versions](https://pytorch.org/get-started/previous-versions/).

The intended principal installation command, after creating that environment, is:

```bash
.venv-training-gpu/bin/python -m pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cu124
```

Install the existing project dependencies into this environment as well: NumPy 2.2.6, Gymnasium 1.1.1, PettingZoo 1.24.3, and the GUI, analysis, ontology, and test dependencies needed for the verification commands. Reuse the currently qualified versions where compatible. Record the complete resolved versions, installation sources, dependency check, and environment fingerprint in a separate GPU lock/receipt. Do not reuse the CPU lock's `torch==2.5.1+cpu` entry.

This approval would cover downloading these Python packages and their transitive libraries into the new workspace environment, and executing the local GPU workloads described below with host device access. Existing environments and system drivers remain intact. If the selected wheel cannot be provisioned or a driver change becomes necessary, report the specific problem and request approval for that changed installation scope.

## Ontology and problem-formulation assessment

No ontology refactoring, redefinition, or reformalization is required. The proposed changes alter where neural computation executes and how independent worlds are scheduled. They preserve agent types and roles, observations, private memory, action legality, event ordering within a world, time, infection/conversion, combat, resource semantics, candidate representation, rewards, and network architecture.

Moderate task generation uses existing legal configuration parameters. Initial placements and exposure are experimental conditions, not new game rules. A simulation world remains owned by one process, and its frozen observation batch is submitted using existing engine semantics. Parallel workers do not advance a shared world or share agent memory. The formal ontology and existing semantic tests remain authoritative; the new tests cover execution and experimental provenance.

## Identified issues, proposed changes, and justification

| Cause or gap | Proposed solution | Why this addresses it |
| --- | --- | --- |
| `trainer.py:86–87` rejects CUDA with multiple environment workers; `collector.py:403–421` reconstructs worker networks on CPU. | Extend the existing `spawn` worker path: transport immutable CPU tensor snapshots, reconstruct networks inside each worker, then explicitly move actors, critics, and inference tensors to the configured device. Start with two workers on `cuda:0`. | Each process owns its simulator and CUDA context. Frozen weights and independent controller state are preserved. Collection workers finish before PPO optimization starts; gradients are computed by the learner rather than shared across worker processes. |
| `collector.py:94–119` strips the device for portable artifact identity, then reloads frozen policies without restoring the execution device. Evaluation can therefore report a CUDA request while actually using CPU. | Keep portable artifacts, but restore the explicit runtime device when constructing the pinned behavior model; validate actual placement. Apply this to both learned factions and historical opponents, including converted controllers. | Artifact identity stays independent of hardware while the executable model honors the requested placement. Device assertions and kernel traces test the actual call path. |
| `evaluation.py:73–95` runs cases sequentially; `marl/cli.py` exposes no evaluation device/worker options. | Add `evaluate --device` and `--env-workers`, and a spawn-safe per-case evaluator. Keep bounded concurrency, stable case ordering, incremental reports, immutable outputs, and failed-case retention. | The same declared worlds can run concurrently without altering within-world semantics or silently dropping failed units. CUDA inference is explicitly configured for every learned policy. |
| `freeze_selection` reloads actors on CPU, while sealed evaluation compares device in the inference variant. The current tuning path validates focal actors against utility but jointly seals both actors. | Freeze actual validation inference settings and separate Human-versus-utility, Zombie-versus-utility, and learned-pair conditions. Bind focal and opponent identities, artifact hashes, split hash, execution settings, and validation evidence to each condition. Enforce those bindings during held-out evaluation. | GPU validation and GPU testing use the same declared execution profile and opponent condition. Preserve existing device/variant checks rather than bypassing them. |
| Preflight currently checks availability but not actual kernels or parallel execution. | Add measured execution receipts and a bounded study driver. Record model/input/output/gradient placement, CUDA kernel traces, peak memory, worker PIDs and overlapping execution intervals, complete-world costs, and optimizer updates. | A device flag or two configured workers alone cannot prove GPU computation or concurrency. Independent runtime evidence makes those claims reviewable. |

Primary affected components: `marl/collector.py`, `trainer.py`, `evaluation.py`, `tuning.py`, `cli.py`, execution/resource helpers, supplemental tests, experiment recipes, study scripts, and documentation. Checkpoint environment metadata may need richer CUDA/device/determinism provenance; that extension must be versioned or handled with explicit compatibility rules.

The existing actor architecture, encoder, and candidate modules should not need changes. Existing portable actors should remain loadable. Exact training checkpoints pin executable sources and environments, so this study starts fresh; the CPU smoke checkpoint is not silently migrated to CUDA.

Python's existing spawned process pool is sufficient for this single-GPU study. No distributed framework is proposed. CUDA subprocess execution uses `spawn`, consistent with [PyTorch multiprocessing guidance](https://docs.pytorch.org/docs/2.15/notes/multiprocessing.html). Neural computation runs on GPU; event scheduling, geometry, history storage, and rule-based utility baselines run on CPU. GPU use does not imply that every simulator operation becomes a CUDA operation.

## Proposed experiment and execution order

1. **Provision and qualify the environment.** Verify imports and dependencies; record driver/runtime/library versions and GPU identity; execute actual model forward/backward/optimizer operations. Set deterministic execution controls, including `CUBLAS_WORKSPACE_CONFIG=:4096:8`, before CUDA initialization. Fail explicitly if CUDA is unavailable. Do not fall back to CPU while labeling the run GPU.
2. **Add and freeze supplemental tests before implementation.** Retain the original Task 3 suite. Cover the GPU and parallel behaviors listed below independently, then implement the scoped changes. Keep production and test provenance for the eventual qualification.
3. **Prepare moderate tasks.** Start with stage 2: 32 initial identities (21 Humans, 11 Zombies), 600 simulated seconds, 300-second incubation, and all eight specialist roles. Use the open, scarce-resource, infection, and barrier families. Proposed counts per family are 8 training, 4 validation, and 4 sealed test cases: 32/16/16 total, with disjoint layout identities and seed namespaces.
4. **Verify non-triviality using training cases only.** Run and retain training-family probes. Require observed decisions from both species and all declared roles, combat contacts and attacks, infection and conversion events, resource interactions, and obstacle-constrained decisions across the probe set. Inspect event outcomes, not merely the presence of objects or action candidates. If sparse layouts fail this exposure gate, adjust legal training-generator placement/resource parameters and regenerate disjoint splits before freezing the study. Any changed distribution is documented; sealed outcomes never guide it.
5. **Profile a fixed complete-world workload.** Compare one and two spawned workers on the same cases, seeds, policies, and device, with one tensor-library thread and one engine worker per world. Profile four workers only if memory headroom and the two-worker results justify it. Measure collection and optimization separately, startup costs, full-history storage, peak GPU/RAM use, and process overlap. Equal tiny decision targets are not comparable workloads because complete-world overshoot differs. Use at least two concurrent workers for the deliverable, and report any measured slowdown honestly.
6. **Freeze and train a bounded first model pair.** Use MAPPO/GAE, hidden size 128, candidate cap 128, rollout target 8,192, sequence length 32, burn-in 16, minibatch 256, four PPO epochs, and one initialization seed (`20261129`). Retain the existing league and objective. Plan eight alternating completed updates, four per species. A driver requests one additional rollout target at a time through cumulative resume targets (`actual_decisions + 8192`), recording every completed world and overshoot. This gives at least 65,536 total learning decisions if all eight updates complete; actual work may be larger. Completion requires genuine actor and critic parameter updates for both species.
7. **Apply measured resource admission.** Before the main run, project all training and evaluation work from the moderate probes. Proposed initial envelope: eight hours of experiment execution and 150 GiB of new retained study data, while preserving at least 100 GiB free disk. Account for checkpoints, validation/test histories, failed attempts, and draining already-started worlds. These are resource limits, not promised completion times. If the measured workload cannot complete within the envelope, report that before launching it; do not shorten worlds or discard required histories to claim success. Do not silently extend the allocation.
8. **Validate and freeze each evaluation condition.** Evaluate the final declared checkpoint, with no hyperparameter search in this pipeline demonstration. Run Human-versus-fixed-utility, Zombie-versus-fixed-utility, and the learned pair; also run the utility-versus-utility reference on the same cases. Use CUDA for learned inference and parallel worlds. Record all outcomes and initial-identity survival separately from current-species cohort scores. Freeze separate condition receipts after validation and before opening the test partition. A procedure can complete even if the model does not beat utility; such an actor is labeled experimental, not qualified for superiority.
9. **Run sealed evaluation once.** Execute the same four conditions on the 16 held-out cases. This is 64 complete held-out worlds, plus 64 validation worlds. No selection changes follow test results. Report completion, survival, conversions/deaths, action outcomes, exposure, failure tails, and resource use. One training seed and this sample size provide descriptive pipeline evidence only; a later capability study requires training-seed replication and variance-based sample planning.
10. **Save, reload, resume, and install.** Preserve both immutable actors, the completed-update checkpoint, catalog, behavior snapshots, full histories, environment lock, study manifest, and reports. Verify GPU actor reload and same-profile training continuation against an uninterrupted reference. Install both actors and demonstrate ordinary framework use, including the GUI picker. Explain that GUI selection defaults to portable CPU inference unless an explicit runtime device is supplied; ordinary simulations keep fixed weights. Verify supported runtime device configuration and conversion behavior rather than promising a nonexistent GUI GPU selector.
11. **Write the demonstrated guide and qualification report.** Use the exact commands, paths, artifact IDs, measurements, and results from this execution. Include restart/recovery and limitations. Mark incomplete or failed stages explicitly.

Data preparation means on-policy collection of fresh simulation trajectories under frozen behavior policies. The training process does not relabel arbitrary saved histories as fresh PPO experience.

## Required verification

| Area | Required evidence |
| --- | --- |
| CUDA execution | Real actor inference and critic computation on GPU during collection; actor/critic gradients and optimizer updates on GPU; GPU learned-policy inference in validation and sealed testing. Record kernel traces and finite tensors. |
| Parallel execution | At least two distinct overlapping world-worker processes using the declared execution profile; bounded worker count, deterministic case association, and cleanup after failures. |
| Placement failures | Invalid/unavailable device is an explicit failure; CPU fallback cannot produce a passing GPU receipt. Learned historical opponents and post-conversion decisions preserve the intended device. |
| Numerical behavior | CPU/CUDA forward comparisons within declared tolerances on fixed observations; finite probabilities, gradients, loss, and KL. Do not require bitwise CPU/CUDA trajectories. Compare one/two-worker results under the same device and fixed inputs. |
| Frozen policies and private state | No weight change within a collected world; correct artifact identity, recurrent state, controller lifecycle, independent RNG streams, and legal engine outcomes. |
| Recovery and portability | Actor save/load equivalence on the same device; CPU-portable exports; GPU completed-update continuation; retained failures and immutable previous checkpoints. No claim of mid-world training resume. |
| Experiment integrity | Disjoint splits, no sealed-data use during development, validation-to-test condition/device/opponent matching, altered-artifact rejection, and complete result accounting. |
| Regression | Re-run the existing Task 3 cases and relevant architecture, lifecycle, persistence, training, browser/install, formal, and legacy regressions against the final build. Report actual scope and omissions. If changes reach the core decision service, persistence, or scheduler, reassess the full default-scale regression requirement before proceeding. |

## Deliverables after approval

- A pinned GPU environment record and measured GPU/parallel qualification receipts.
- Supplemental execution tests, implementation fixes, reproducible study driver, recipes, and frozen split/condition manifests.
- A trained Human artifact and Zombie artifact, completed-update checkpoint, catalog entries, full histories, and validation/held-out reports.
- `docs/marl/GPU_TRAINING_GUIDE.md`, linked from `docs/MARL.md`: setup, host versus sandbox access, GPU verification, task preparation, profiling, training, monitoring, saving, loading, exact resume, validation, sealed testing, interpretation, installation, GUI/CLI use, relocation, and troubleshooting. It will distinguish executed commands from optional future extensions.
- A qualification report separating software correctness, actual hardware use, successful optimization, and any unsupported capability claims.

## Approval requested

Approval received for the isolated CUDA Python installation, scoped pipeline fixes and supplemental tests, and bounded local study above. The following paragraph records why approval was requested; it is not a new approval gate.

This pause follows the master plan's explicit requirements: “Wait for my approval before continuing” for identified issues and modification plans (lines 39–52), and “explicitly inform me and ask for approvals before continuing” when installing GPU-related libraries (line 71). The concrete hardware audit, causes, proposed remedies, ontology assessment, experiment, and verification criteria are provided here for that review.
