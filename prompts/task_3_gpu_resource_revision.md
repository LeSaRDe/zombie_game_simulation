# Task 3 GPU study: measured resource decision

Status: **Option B, the smaller local pilot, was approved by the user on November 30, 2026** with the reply “Smaller local pilot.” The pilot executes under total limits of 22 active experiment hours and 213 GiB, including prior usage, while preserving at least 100 GiB free disk. Option A is not approved. Candidates 01–03 retain their original receipts and resource limits. The [authorization receipt](../artifacts/task3/gpu-study-v1/pilot-authorization-v2.json) binds the preserved proposal and exact selected scope. Candidate 04 completed all four training updates, 32 final evaluation worlds, installation and core summary. Saved-tensor and CUDA checkpoint checks, retained runtime verification and the first GUI demonstration also passed. Final recorded costs are approximately 12.93 active hours/108.77 GiB, with 271.68 GiB free, within the selected limits. See the current handoff and training guide for delivery evidence and behavioral limitations.

At the time of the proposal below, candidate 03 had completed software qualification, moderate collection and both GPU optimizer profiles, and eight inference-cost worlds. Its original eight-update main training and final evaluations had **not started**. The [admission receipt](../artifacts/task3/gpu-study-v1/candidate-03/admission.json) is `REFUSED`; the coordinator stopped there as designed.

## Why a decision is necessary

Step 7 of the [approved execution plan](task_3_gpu_parallel_execution_plan.md) says: “Do not silently extend the allocation.” It also prohibits shortening worlds or discarding required histories to claim success. The projections derived from current measurements exceed the approved experiment-time and retained-data limits, and the full scope would violate the 100-GiB free-disk reserve. Actual work so far remains within the original limits. Increasing a logical storage limit alone would not supply the missing physical space.

The [closed admission summary](../artifacts/task3/gpu-study-v1/admission-summary-closed-v1.json) and [independent arithmetic audit](../artifacts/task3/gpu-study-v1/independent-completed-admission-audit-v1.json) agree. Current recorded usage is **4.7734 active hours and 40.8901 GiB** across retained candidates, including failures, recovery, profiling, measurement, and charged overhead. Free workspace disk at the closed snapshot was about **340.50 GiB**. Paused time and time waiting for this decision do not add experiment hours.

The original scope's projection uses two Human worlds and eight Zombie worlds per update. The measured minimum is 6,750 Human decisions per world but only 1,313 Zombie decisions per world against utility; an 8,192-decision target therefore requires up to four two-worker waves in that measured Zombie case. The formula conservatively combines those minima with observed maximum optimizer decision counts and world sizes. These are admission estimates, not guaranteed actual counts or runtime bounds for unseen trajectories.

## Measurements retained

Each condition used the same two training-origin cases, 32 initial agents, the full 600-second horizon, and two overlapping worker processes. Neural policies used **initial frozen weights**, not final trained actors. The independent [cost receipt audit](../artifacts/task3/gpu-study-v1/evaluation-cost-receipt-audit-v1/report.json) and [policy/completion check](../artifacts/task3/gpu-study-v1/evaluation-cost-receipt-audit-v1/completion.json) passed.

| Inference-cost condition | Complete pair time | Retained increment | CUDA kernels in captured trace windows |
| --- | ---: | ---: | ---: |
| Utility reference | 235.04 seconds | 1.189 GiB | 0, CPU rules |
| Human versus utility | 1,091.43 seconds | 3.879 GiB | 496 |
| Zombie versus utility | 282.16 seconds | 1.322 GiB | 490 |
| Neural pair (`learned-pair` condition label) | 1,878.75 seconds | 4.794 GiB | 986 |

Both earlier four-epoch PPO profiles completed on CUDA with actor and critic changes recorded by the frozen driver's in-process digest checks. Human profiling took 3,694.27 seconds on 19,298 distinct decisions; Zombie profiling took 1,841.16 seconds on 9,732. Their updated profiling tensors were not exported as trained deliverables. See the [qualification record](../docs/marl/GPU_QUALIFICATION.md) for the evidence and limitations.

## Reviewed options and selected scope

All allocations in this table are **totals including the 4.7734 hours and 40.8901 GiB already consumed**, rather than additional allowances.

| Scope and resources | A: Preserve the original scope | B: Smaller local pipeline pilot |
| --- | --- | --- |
| Completed optimizer updates | 8: 4 per species | 4: 2 per species |
| Learning-decision target per update | 8,192 | 4,096 |
| Guaranteed minimum if all updates finish | 65,536 distinct learning decisions | 16,384 distinct learning decisions; actual complete-world collection may overshoot |
| Training case pool | Existing 32 cases, unchanged | Existing 32 cases, unchanged |
| Validation cases per condition | 16 | 4: one predeclared case per family |
| Sealed test cases per condition | 16 | 4: one predeclared case per family |
| Final evaluation worlds, all four conditions | 128 | 32 |
| Projected training worlds | 40 | 12 |
| Projected additional active time | 58.2903 hours | 16.9791 hours |
| Projected total active time | 63.0636 hours | 21.7525 hours |
| Projected additional retained data | 615.5247 GiB | 171.2186 GiB |
| Projected total retained data | 656.4147 GiB | 212.1086 GiB |
| Proposed rounded total limits | **64 active hours / 657 GiB** | **22 active hours / 213 GiB** |
| Additional free disk needed now | **At least 376 GiB**, preserving the 100-GiB reserve | **None at the observed snapshot**; projected free space is about 169.28 GiB |

**Option B is recommended for the immediate pipeline demonstration on this machine.** It retains moderate complete worlds, GPU optimization of both species, parallel collection and evaluation, four opponent conditions, sealed testing, checkpoint continuation, and installation demonstrations. It changes the original update/rollout/evaluation scope and does not satisfy the original 65,536-decision guarantee. Its small evaluation sample supports pipeline checks and descriptive observations only. The training sampler remains random over the existing pool; four updates do not guarantee that every family appears in collected training worlds. Actual coverage must be reported.

For option B, predeclare selection of the first occurrence within each family in each already-frozen partition's order, using case metadata before opening any held-out outcomes. Bind those exact identities in a new immutable subset manifest. Never choose the first four global rows, because partition files group families. No subset has yet been selected or evaluated.

Both options retain 32-agent/600-second worlds, 300-second incubation, all eight roles, the existing four families and objectives (`alpha=.25`, `eta=.5`), MAPPO/GAE, architecture, four PPO epochs, seed 20261129, two CUDA world workers, and the 100-GiB physical free-space guard. They use this machine; no cloud service, driver replacement, or other-file deletion is authorized by this proposal.

The same reviewed estimation method is used for both columns: whole two-worker waves, observed focal minima/maxima, per-species PPO rates, worst measured raw retained-world sizes, measured per-condition inference costs, a 1.5 safety factor, and 256 MiB/60 seconds per checkpoint. Option B uses four checkpoint reserves instead of eight. Final audit, installation, and GUI/runtime demonstrations are required but lack separately measured cost line items. The padding and rounding are not proof that they or future policies fit; actual resource guards remain active, and another shortfall must be reported before extending limits. No compression saving is credited.

## Execution under approved option B

1. Record the selected option and exact approved limits. Recheck available disk; option A additionally requires the stated physical space to be made available. Do not remove unrelated files or assume that an approval alone creates space.
2. Preserve candidate 03, its `REFUSED` admission, all original failures, and the closed ledger unchanged. Prepare a new immutable study candidate that carries all prior usage and explicitly reuses the verified split, profile, cost, source, and environment evidence. Do not rerun completed profiling or relabel its initial actors as trained models.
3. Review the new orchestration and resource guards against the chosen scope. Keep the qualified production implementation unchanged unless a separately justified issue is found. Test attempt preservation, cost accounting, scope/selection bindings, and refusal behavior. Option B requires an explicit subset manifest and count-aware audit/demo targets; it must not be reported as passing the original eight-update study.
4. Run admission under the chosen limits before training. If admitted, complete the declared alternating updates with actor and critic changes for both species, full histories, immutable exports, and completed-update checkpoints. Keep exact-resume and frozen-opponent checks.
5. Validate all four declared conditions, freeze their identities/devices/opponents, then open the chosen sealed partition once. Retain failures. Do not change selection after test outcomes.
6. Audit saved actors and checkpoints, demonstrate ordinary runtime CUDA inference and conversion/reload, install both actors through the framework/GUI, and finish the demonstrated guide with actual artifact IDs and results. Label the models experimental; do not claim convergence, superiority, or cooperation from this single-seed study.

The [current handoff](task_3_gpu_study_handoff.md) records the stopped state and exact evidence needed to continue. The historical [pause handoff](task_3_gpu_resume_handoff.md) remains intact.
