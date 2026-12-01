# Task 3 GPU study: approved smaller pilot completed

Updated December 1, 2026. **The approved four-update smaller local pilot completed training, evaluation, installation, saved-artifact checks, runtime verification and the first GUI demonstration.** All experiment processes have exited. The final independent delivery review passed 325 checks; no experimental rerun or other task work remains after the final documentation checks.

## User intent and authorization

The current step in `prompts/zombie_game_plans.md` is the first non-trivial Human/Zombie training pipeline using GPU and parallelism, with a comprehensive training/testing/evaluation/save/load/framework guide. The user approved isolated CUDA installation and scoped fixes, requested a pause, then resumed and selected **“Smaller local pilot.”** That choice authorized four alternating updates (two per species), a 4,096-focal-decision rollout target, 32 final evaluation worlds, total 22 active experiment hours and 213 GiB retained data including all earlier work, and a 100-GiB free-disk reserve. The larger eight-update proposal remains unapproved and unexecuted.

The [authorization](../artifacts/task3/gpu-study-v1/pilot-authorization-v2.json) has SHA256 `2066f913cd06c7a808a7d7d31f63695213753f16e34f9a4b1a49ed21be017eba`. The user's master plan is unchanged, SHA256 `73535ac0ff1ee825e9d5f1130583cba09417985f0cdd79d71b32df8626ece668`.

## Completed deliverables

- [Comprehensive guide](../docs/marl/GPU_TRAINING_GUIDE.md): exact demonstrated environment, GPU settings, preparation/admission, training/checkpoints, validation/strict selection/sealed testing, results, save/load/install/GUI and a separately labeled future-study workflow.
- [Qualification](../docs/marl/GPU_QUALIFICATION.md): final GPU 11/11 cases with zero skips, CPU 18/18 commands, pilot 175-check orchestration review, final evaluation review, artifact/continuation checks, retained failures and evidence limits.
- [Training receipt](../artifacts/task3/gpu-study-v1/candidate-04/trained.json): four updates; 50,993 distinct learning decisions, Human 35,090/Zombie 15,903; eight complete 32-agent, 600-second training worlds; 782 actor steps, 276 critic steps and 2,137 captured optimizer CUDA kernel events.
- [Final evaluation summary](../artifacts/task3/gpu-study-v1/candidate-04/summary.json): all 16 validation and 16 once-only sealed worlds passed, four conditions with one case per family. [Independent review](../artifacts/task3/gpu-study-v1/pilot-final-evaluation-review-v1/report.json) passed 2,447 recorded checks and recomputed 7,900 CUDA kernel events. Summary's pending-delivery text is its immutable core-time snapshot; later receipts close those checks.
- [Installed actors](../artifacts/task3/gpu-study-v1/candidate-04/installed.json): Human `marlHuman/ea720d5059a4fb8a16ca`, Zombie `marlZombie/45d11682c27d60c7420f`. Directories: `candidate-04/training/actors/update-000004/human` and `zombie`.
- [Final checkpoint](../artifacts/task3/gpu-study-v1/candidate-04/training/checkpoints/update-000004/manifest.json): full completed-update training state. Pointer-file SHA256 `9f2eff937783897952cd0d2a6de11662cfc7a4d106e316728cd698dfb2219993`; manifest-file SHA256 `62796881b2cb6557dcf13b6b04b0dc486a74a90f9690e92a8c5602d5bf615389`; training payload SHA256 `f9966eadcb103c2723b687951d621f55e199ef604893d12cc9b497689e1213ab`.
- [Saved-tensor audit](../artifacts/task3/gpu-study-v1/candidate-04/final-checks-01/tensor-audit.json) and [CUDA checkpoint diagnostic](../artifacts/task3/gpu-study-v1/candidate-04/final-checks-01/checkpoint/report.json) passed. Fixed-input optimizer roundtrip is bitwise equal; it is not a fifth main update.
- [Runtime verification](../artifacts/task3/gpu-study-v1/candidate-04/final-checks-02/runtime-verification.json) and [GUI demonstration](../artifacts/task3/gpu-study-v1/candidate-04/final-checks-02/gui/report.json) passed under the [closing continuation](../artifacts/task3/gpu-study-v1/candidate-04/final-checks-02/status.json). Runtime captures verify exact restoration, conversion/controller/memory behavior, both CUDA actors and 484 kernels. GUI installed/selected the exact final pair and completed its independent two-second world using ordinary CPU defaults; GUI CUDA placement was not instrumented.

## Preserved failure and narrow verification recovery

The [original final-check attempt](../artifacts/task3/gpu-study-v1/candidate-04/final-checks-01/status.json) remains FAIL. Its ordinary runtime simulation and checkpoint reload completed, but the helper counted a generic conversion commit and its detailed causal transition as two conversions. The engine and ontology exporter already distinguish them correctly, so no ontology or production change was required. A separate read-only verifier checked the logical causal pair, infection closure, correct model/memory replacement, five exact restored capture components, checkpoint pins and actual CUDA traces. It used retained evidence only: zero new worlds, model loads, SQLite connections or GPU execution. The original script, report, files and charged FAIL remain unchanged.

The [recovery qualification](../artifacts/task3/gpu-study-v1/pilot-runtime-recovery-review-v1/qualification.json) passed 112 independent checks. The separately frozen continuation reused passing tensor/checkpoint checks, verified runtime evidence, then performed the first GUI demonstration. No main training, final evaluation or passing check was repeated.

Main execution freeze SHA256: `994a7c391a73ea9b2144b82d99cb1b912a608b710ab22a810badd25a858f4a23`.
Original postcheck freeze: `ddf509af3db7849168ffde8fa06ec2f8a7700a56c58935ff6fb2a69093944160`.
Continuation freeze: `4b52aed72ec18def51a448551191b05a733aa0b9c69a56bc02c4cbe49ea64b6a`.
All 24 pre-continuation ledger rows were preserved; their original file SHA256 was `07e516eca4dbfdca294ae5804cde6085812d669f5766c3a5bd150a1e6924b5cc`.

## Resource and process closure

The [closed ledger](../artifacts/task3/gpu-study-v1/candidate-04/ledger.json) records **46,533.770867 active seconds (12.9260 hours)** including 4.7734 hours carried from candidates 01–03 and failed experiment attempts. Retained data is approximately **108.77 GiB**, with **271.68 GiB free** at final coordinator completion. No deletion or compression credit was applied. Read-only verification/documentation time is separate from experimental phase accounting.

The [core resource observer](../artifacts/task3/gpu-study-v1/resource-observation-05/summary.json) completed 2,930 samples with zero GPU-query errors: 7.647 GiB peak sampled tracked RSS and 1,134 MiB tracked GPU memory. Device-wide values include unrelated applications. No process-memory sampling is claimed for the short postchecks; their actual CUDA probes and guarded receipts are retained. Two attempted postcheck observer launches failed before observation (invalid interval, then target already exited); both are preserved and confer no measurement evidence.

Main coordinator PID 868375/session 80766 and observer PID 868483/session 92516 exited 0. Original final-check coordinator PID 908275/session 52903 exited 1 at its verifier assertion; its child groups are gone. Continuation PID 910592/session 95503 exited 0, with both child groups gone. These are historical identities, not permission to signal a future process reusing a PID. No active experimental work remains.

The [final independent review](../artifacts/task3/gpu-study-v1/pilot-runtime-recovery-review-v1/final-completion-report.json) passed 325 checks: all 137 production files and nine postcheck helpers unchanged, all 43 original failed-attempt files preserved, 29 closed ledger rows with the original 24 unchanged, and all 16 recorded PIDs/13 owned groups absent. GUI durable history contains five Human and two Zombie decisions from the final actors with no model errors/fallbacks. Its committed WAL was read through a pinned copy and clean backup; original DB/WAL/SHM remain intact.

## Interpretation and any future work

These are first non-trivial trained policies and a completed pipeline pilot. Against fixed utility opponents, both learned species have lower sealed cohort scores and normalized initial-controller lifetimes than their utility references. The learned pair changes both policies and does not establish fixed-opponent superiority or cooperation. One initialization seed, two updates per species and one sealed layout per family do not establish convergence. Human focal training sampled no infection-family world; all four families occurred overall and in evaluation.

Keep all prior measurements and refused candidate-03 allocation in the [historical record](../docs/marl/GPU_STUDY_MEASUREMENTS.md). Do not rerun frozen coordinators, alter old failures, replace selected actors, repeat sealed tests or silently extend the scope. Any future capability experiment needs its own declared training replication, held-out cases, selection rules and measured resource allocation. The guide's future-study commands are explanatory and have not launched another study.
