# Task 3 GPU study: paused handoff

**Status: PAUSED at the user's explicit request, November 29, 2026, 23:37 UTC. Do not resume automatically.** All study, worker, observer, and stop-watcher processes were verified exited. No background training or scheduled restart remains. Resume only when the user asks.

The request was: “Can you pause your work now, and pick up from where you are later? Make sure you can do this.” This handoff preserves the overall work. Exact mid-world training/collection resume is not implemented: the interrupted second profiling world must restart in a fresh output directory. Completed work must not be rerun unnecessarily or overwritten.

## Authorization and unchanged limits

- User approved [the execution plan](task_3_gpu_parallel_execution_plan.md): isolated CUDA installation, scoped fixes, GPU/parallel study, tests, evaluation, and comprehensive guide.
- Use this machine; cloud/GPU scaling remains optional. Objective: cohort survival balanced with individual survival (`alpha=.25`, `eta=.5`).
- Main study remains eight alternating updates, four per species, rollout target 8,192 per update; at least 65,536 learning decisions plus complete-world overshoot.
- Moderate worlds: 32 initial identities (21 Humans/11 Zombies), 600 simulated seconds, incubation 300, four families, all eight specialist roles.
- Splits: 32 training, 16 validation, 16 test cases. Four evaluation conditions mean 64 validation +64 sealed-test worlds. One initialization seed `20261129`. No capability/convergence/superiority claim.
- Global experiment envelope: **8 active experiment hours, 150 GiB retained study data, at least 100 GiB free disk**. Carry failures and prior candidates forward. Paused wall-clock time is not charged because the running phase was closed.
- At pause: **4,113.758 seconds (1.143 hours), 12,448,395,355 bytes (11.593 GiB)** charged; approximately 369.84 GiB disk free. Future phases must recompute actual storage. Do not expand the envelope silently.

## Completed and reusable

1. Isolated `.venv-training-gpu`: Python 3.12.3, PyTorch `2.5.1+cu124`, CUDA runtime12.4, cuDNN9.1; [dependency lock](../requirements-learning-gpu.lock). No system driver/toolkit changes. Original CPU environment untouched.
2. Host GPU verified: RTX A5500 Laptop, 16GiB, driver580.178.04. The restricted sandbox hides GPU devices; actual GPU commands require approved host access. Availability, actual tensors, kernel traces, gradients, and optimizer changes were checked.
3. Scoped production fixes implemented: spawned CUDA collection, device-preserving behavior aliases/conversion, deterministic equivalent critic pooling, observed execution receipts, parallel evaluation and CLI controls, strict per-condition selection, checkpoint CUDA provenance, and collector current-world reads avoiding full aggregate serialization. Core ontology, engine rules, rewards, actor architecture and encoders were not changed.
4. Final GPU suite: **11/11 PASS, zero skips**, [report](../artifacts/task3/gpu-tests/v3/report.json), [provenance](../artifacts/task3/gpu-tests/v3/provenance.json). Frozen assertions unchanged across attempts.
5. Final CPU qualification: **all18 commands PASS, no changed source pins**, [report](../artifacts/task3/gpu-cpu-regression-v2/qualification.json). Includes278 Task3 cases, selected543 legacy cases, architecture/formal/differential/browser/rendering coverage. Full default1000-agent and optional scaling/mid-world-training-resume profiles remain excluded as documented.
6. Four complete moderate utility probes passed all six exposure gates:22,547 decisions,36 infections,16 conversions,52 deaths,25 cures; all roles, combat, resource and barrier interactions. [Probe report](../artifacts/task3/gpu-study-v1/candidate-02/probe/report.json).
7. First serial neural world completed: `candidate-02/profile/workers-1/episode-00-open`; full600s,14,422 decisions (Human9,563/Zombie4,859),1,947.19 wall seconds,1,889.89 CPU seconds,5,920,471,022 retained bytes. Both actors/critics executed on CUDA;661 kernel events. Its `rollout-commit.json` is present.
8. [Training guide](../docs/marl/GPU_TRAINING_GUIDE.md) and [qualification report](../docs/marl/GPU_QUALIFICATION.md) exist; completed versus pending stages are distinguished. They need final measured study results later.

**Main training, profile PPO optimization, validation, sealed testing, and final-actor demonstrations have NOT run. No final non-trivial trained pair has been delivered.** Small qualification actors are correctness fixtures.

## Exact source and evidence state

- Final production build: `f54706152118d9321ceb8495923bb2031c2d1097a5da3762ce25ece527a2fa4f`.
- [Production freeze v3](../artifacts/task3/gpu-study-v1/production-freeze-v3.json) remains authoritative for the completed GPU/CPU qualification.
- Current executable `scripts/task3_gpu_study.py`: SHA256 `ce7cad0ee5b4666bf741b1bd349c8f54c77bd15084754ce6b3804d1818db9132`. **It was not replaced.**
- User master plan `prompts/zombie_game_plans.md`: SHA256 `73535ac0ff1ee825e9d5f1130583cba09417985f0cdd79d71b32df8626ece668`. Its edits/CRLF whitespace belong to the user; leave them intact.
- Candidate02 manifest identity: `3ae8d07586b32bbcb2e5fa876c4c72b5f30959927189aecc39e5d0e9a48a4c9e`.
- Candidate01 interrupted utility prefix remains failed and charged:418.45s/~64MiB. A collector optimization subsequently passed prefix parity, GPU and full CPU regressions.
- Current candidate02 ledger: `probe PASS`489.344s; `profile FAIL`3205.962s due user pause. Pipeline exited with interrupt status; no open RUNNING ledger row.
- Second serial neural world: `candidate-02/profile/workers-1/episode-01-scarce`, last committed policy decision11018 at452.5 simulated seconds. It has **no completion receipt**. Preserve the whole directory, including SQLite WAL/SHM. Do not overwrite, mark it complete, or reuse it as a full world.
- Stop actions: [user-pause-actions.json](../artifacts/task3/gpu-study-v1/user-pause-actions.json). Historical watcher `profile-superseded.json` still says ARMED, but [its pause override](../artifacts/task3/gpu-study-v1/candidate-02/profile-superseded-user-pause.json) records that the watcher exited before triggering.
- Observer finished: `artifacts/task3/gpu-study-v1/resource-observation-01`. Late-start and sampled-memory limitations are recorded. All task PIDs757989,767662,767842,767843,781975,785347 exited. Old exec sessions must not be resumed.
- [Work status](../artifacts/task3/gpu-study-v1/work-status.json) is PAUSED. No commits/PRs were requested or created.

## Measurement revision prepared, not applied

The initial admission formula assigns full training+critic costs to all128 evaluation worlds. The first measured neural world shows why that conservative projection is too large for the approved envelope. Its serial timing alone is **not** a strict bound on parallel timing. Actual admission has not run; no new allocation is authorized.

Before the pause, we selected a smaller matched benchmark to conserve resources: the first two complete training cases with one and two workers, retaining all four separate utility exposure probes. The approved plan does not fix a profiling case count. Training and final evaluation scope/budgets remain unchanged.

The [pre-parallel declaration](../artifacts/task3/gpu-study-v1/candidate-02/compact-measurement-declaration.json) freezes these case IDs and weights (SHA256 `bab4b802c5243678699f0b86a9b88bfc5262183ff500c544a1ad3ea2859b8245`):

- Open: `36609d2ad8c4b80872fa4f1a97da56516587191b66768be77353c1b778e92584`.
- Scarce: `29552f6f455a2ee69b5fb00058cf22931d1a0f7804bda5bed0fa2b1945b5ca82`.

Prototype: `artifacts/task3/gpu-study-v1/task3_gpu_study_v2_candidate.py`, SHA256 `8759c5f2e9206770de914b656e4b1ed225a992dfd27927abfa8856654111fc7d`. It carries prior costs, verifies reusable full histories/commits/settings/source/environment/weights, profiles the two-worker pair and both PPO optimizers, then measures four inference-only conditions on those same two TRAINING cases (`split=development`). Admission uses measured per-condition evaluation costs, conservative opponent-aware focal decision counts, raw storage,1.5 safety factor, and checkpoint reserves.

Independent mechanical review: `v2-review-checks-v4/report.json` has12 PASS checks against that hash, covering unchanged main protocol/budget methods, reuse/pin/WAL failures, budget carry, scaling, raw storage, reserves, and low/zero focal counts. Earlier failed review attempts are retained. Overall human review was interrupted; do not treat the prototype as approved for execution yet.

**Pause recovery changes the prototype's prerequisites:** it expects BOTH original serial worlds complete in their declared directories. Only the first is complete. The scarce world must be rerun in a fresh directory, with the same frozen weights/case/seed/settings and charged recovery phase. Then add an immutable recovery amendment linking the original declaration and new receipt; revise/review the prototype's verified reuse paths and timing basis. Never edit the original declaration/partial world or include paused time in speedup/budget estimates. Noncontiguous serial runs require explicitly reported active per-world timings, not an elapsed timestamp span across the pause.

## Resume order

1. Read this handoff, the master plan and approved execution plan; confirm the user has requested resumption. Inspect current git status and verify production/source/environment pins. Do not reinstall CUDA or rerun passing suites unless sources/environment actually changed.
2. Preserve the current driver before changing it (e.g. `study_driver_before_compact.py`, verify `ce7cad…`). The existing `study_driver_v1.py` is an older archive with SHA `fcd381…`; it is not the current executable.
3. Review the prototype and adapt the recovery path/timing provenance described above. Recollect only the interrupted scarce case under the unchanged production code into a **fresh** directory, using a charged phase. Keep the original failed attempt and all its costs. Use a guarded main entry point for spawned Python work.
4. Optional prepared diagnostic `archive_feasibility.py` can measure gzip1 copies of the completed open episode: default5min/8GiB source, original files retained, exact streaming decompression hash check. It has not run. It imports the CURRENT old Study, so run it before replacing the old driver or explicitly load the verified old implementation. It cannot overlap a running phase. Do not count hypothetical compression savings or remove pinned originals.
5. After independent review and durable recovery receipts, apply the measurement driver, record a new execution freeze with the same production build and new driver hash, and prepare a new candidate carrying **all** prior candidate/failed/recovery/diagnostic costs. `--reuse-driver` must point to the archived original `ce7cad…` source. Never reset the budget by creating a new candidate.
6. Run verified exposure reuse, two-case matched parallel profiling, both PPO timings, actual inference-cost profiling, then resource admission. All cost-profiling cases originate in TRAINING. No held-out outcomes may guide development.
7. If the complete unchanged study does not fit, preserve the refusal and prepare a concrete measured resource/scope proposal for the user. The approved plan explicitly forbids silently expanding the allocation. Do not launch main training under a refused gate.
8. If admitted, complete eight updates; then16-case validation in four conditions, separate strict selection freezes, sealed16-case testing in the same conditions, actor installation, audits/demos, and final guide/report.

Environment prefix for GPU work (host access):

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. \
CUBLAS_WORKSPACE_CONFIG=:4096:8 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
.venv-training-gpu/bin/python <reviewed-script-and-arguments>
```

## Prepared downstream checks

- `artifacts/task3/gpu-study-v1/audit_final.py --study <final-study> --freeze <final-execution-freeze>`: CPU-only audit of all eight immutable checkpoints, actual actor/critic changes versus exact initialization and prior update, unchanged frozen species/optimizers, finite state, counts, CUDA traces, overlap, source pins and exports. It correctly rejects incomplete studies.
- `framework-demo/runtime_cuda.py --human <final-human> --zombie <final-zombie> --catalog <fresh-catalog> --output <new-directory> --device cuda:0`: ordinary runtime, controlled conversion, CUDA forward/kernel evidence and exact runtime-checkpoint continuation. Prepared/static-checked, not executed.
- `framework-demo/gui_install.py` with the same actor arguments and a separate fresh catalog/output: install/select/validate/launch, GUI+API completion and screenshots. Ordinary picker defaults to CPU; no GUI GPU selector. Prepared/static-checked, not executed. Inspect screenshots after execution.
- `profile_four_workers.py` and `evaluation_cost_probe.py` are optional artifact prototypes for the previous study layout; not executed, and need compatibility review before use. Four training workers can increase whole-wave overshoot/storage rather than halve update duration. Training and evaluation concurrency should be considered separately.

All helper paths above are under `artifacts/task3/gpu-study-v1/` unless otherwise stated. No helper should execute automatically on reading this handoff.

## Durable pause snapshot

[Pause manifest](../artifacts/task3/gpu-study-v1/pause/manifest.json) records the source bundle and patch checksums. `pause/source-and-handoff.tar.gz` preserves the frozen production files, current driver, prototype, GPU tests, helper scripts, lock and documentation; `pause/working-tree.patch` preserves tracked changes. These are recovery copies, not instructions to overwrite later user changes. Verify hashes and reconcile changes before restoring. Large histories and the isolated environment remain at their original workspace paths and are not duplicated into the source bundle.
