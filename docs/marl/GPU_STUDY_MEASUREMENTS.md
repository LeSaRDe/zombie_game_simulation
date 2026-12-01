# Historical GPU study measurements and original procedure

**Historical record:** this page preserves the completed measurements, refused original allocation, and original eight-update procedures before the approved four-update pilot. All status statements below describe that archived snapshot. The smaller pilot has since completed; use the [current pilot guide](GPU_TRAINING_GUIDE.md) for its results. Commands below are retained for explanation; they are not restart commands.

## Archived snapshot before pilot launch

**Approved continuation:** on November 30, 2026, the user selected the smaller local pilot: four updates (two per species), a 4,096-decision rollout target, and 32 final evaluation worlds, under total limits of 22 active hours/213 GiB with a 100-GiB free-disk reserve. Preparation and scoped review are underway. The measurements and refused eight-update study below remain historical evidence; no new training job has launched yet. See the [selected resource plan](../../prompts/task_3_gpu_resource_revision.md) and [current handoff](../../prompts/task_3_gpu_study_handoff.md).

**Execution status: measurements completed; admission REFUSED.** The isolated CUDA installation, all 11 GPU/parallel qualification cases, and all 18 CPU qualification commands passed. Four utility probes passed every exposure gate; both full neural collection worlds and both four-epoch CUDA PPO profiles completed. The reviewed continuation completed **all eight inference-cost worlds across four conditions**, then stopped at resource admission. **No coordinator or observer remains active.** The main eight-update training run, final Human/Zombie actors, validation, sealed testing, installation, and runtime/GUI demonstrations remain pending. The projected remaining requirement is approximately **58.29 additional hours and 615.52 GiB**, or **63.06 total hours and 656.41 GiB including retained work**, beyond the approved eight-hour/150-GiB allocation. Cost-collection worlds used initial frozen measurement policies; these results are not final trained-model results. Earlier failed attempts remain retained and charged.

Sections 3–13 record this study's completed measurements, refused admission, and remaining procedures. Section 14 describes independent future studies through the general CLI/APIs. The v3 driver is specialized to this recovery: omitting `--carry-from` does **not** start a fresh independent study. The original coordinator stopped on its retained preflight failure; the reviewed continuation later completed evaluation-cost attempt 2 and stopped at admission. Neither coordinator can be restarted as an implicit retry. Its wrapper invokes unchanged phase functions with the exact timestamp amendment. Direct driver commands below explain those functions; they are not permission to bypass refused admission, and reuse-checking phases still reject the original timestamp pins. The user has now authorized the smaller pilot; its new execution procedure and admission are being reviewed before launch.

The [current handoff](../../prompts/task_3_gpu_study_handoff.md) records the stopped state. The [resource decision proposal](../../prompts/task_3_gpu_resource_revision.md) compares the original scope with a smaller local pilot; option B is approved and option A remains unapproved. The [historical pause handoff](../../prompts/task_3_gpu_resume_handoff.md) preserves earlier failures and recovery history; work resumed only after the user requested it. The first interrupted probe and original interrupted neural profile remain failed evidence, with their active execution costs carried forward. Completed measurement results are recorded below. Commands for main training and later stages remain procedural examples, and final trained actor paths do not yet exist for this study. The [model guide](../MARL.md) explains the architecture and limitations; the [approved execution plan](../../prompts/task_3_gpu_parallel_execution_plan.md) defines the unchanged scope and resource limits.

For a new experiment, read [environment setup](#1-use-an-isolated-pinned-environment) and [GPU verification](#2-verify-real-gpu-access), then follow the [general CLI walkthrough](#14-start-an-independent-future-gpu-study-with-the-general-cli). For this resumed study, follow the recorded [measurement sequence](#4-reuse-exposure-compare-workers-and-measure-evaluation-costs) and [resource admission](#5-admit-the-complete-study-against-the-budget). Once trained artifacts exist, the [save/load](#11-save-and-load-the-actors), [framework installation](#12-install-and-enable-the-models-in-the-framework), and [troubleshooting](#troubleshooting) sections cover deployment.

This workflow produces two recurrent actors: one shared by Human agents and one shared by Zombie agents. Each controller keeps its own private recurrent state. Training optimizes cohort survival with 25% individual-survival weight. A living Human that converts starts a fresh Zombie controller; its Human individual-return trajectory ends at conversion.

GPU kernels execute the neural models and gradient updates. Independent simulation worlds run in separate CPU processes, each using the GPU for learned inference. Event scheduling, geometry, legal-action checks, utility baselines, and durable histories remain CPU work. Two workers on one GPU are two concurrent world processes, not two GPUs. Measure end-to-end throughput before assuming that additional workers improve it.

```mermaid
flowchart LR
  W1[CPU world worker 1] <-->|observations and actions| G[Local GPU: frozen actor and critic copies]
  W2[CPU world worker 2] <-->|observations and actions| G
  W1 --> R[Complete histories and rollout shards]
  W2 --> R
  R --> L[GPU learner after collection finishes]
  L --> C[Checkpoint and portable actors]
  C -. next frozen version .-> G
```

Each worker owns its world and controller memories. The GPU learner starts after the collection workers finish; it does not change a policy midway through a world.

## 1. Use an isolated, pinned environment

Run commands from the repository root:

```bash
cd /home/fmeng/workspace/zombie_game_simulation
export PYTHONPATH="$PWD/src:$PWD"
export PYTHONDONTWRITEBYTECODE=1
export CUBLAS_WORKSPACE_CONFIG=:4096:8
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
MARL_PY="$PWD/.venv-training-gpu/bin/python"
MARL_STUDY="$PWD/artifacts/task3/gpu-study-v1/candidate-03"
MARL_PRIOR="$PWD/artifacts/task3/gpu-study-v1/candidate-02"
export ZOMBIE_MARL_CATALOG="$MARL_STUDY/catalog.json"
```

The provisioned CUDA environment belongs to this checkout and leaves `.venv-training` intact. It contains Python 3.12.3, PyTorch `2.5.1+cu124`, CUDA runtime 12.4, and cuDNN 9.1. The complete installed stack is pinned in [requirements-learning-gpu.lock](../../requirements-learning-gpu.lock); installation receipts and package metadata are retained under [the environment evidence directory](../../artifacts/task3/gpu-study-v1/environment). The CPU lock explicitly pins `torch==2.5.1+cpu` and cannot provision CUDA.

The initial environment did not have `ensurepip`. The actual CUDA wheel installation therefore used an existing external pip to target the isolated interpreter:

```bash
/home/fmeng/anaconda3/envs/myenv_py314/bin/pip \
  --python .venv-training-gpu/bin/python install torch==2.5.1 \
  --index-url https://download.pytorch.org/whl/cu124
```

The same installer subsequently installed pip and the companion dependencies into the new environment. No system package manager or driver changes were needed. For a clean recreation in a new environment directory, bootstrap pip first, then install the lock:

```bash
.venv-training/bin/python -m venv --without-pip .venv-training-gpu-reproduction
/home/fmeng/anaconda3/envs/myenv_py314/bin/pip \
  --python .venv-training-gpu-reproduction/bin/python install pip
.venv-training-gpu-reproduction/bin/python -m pip install \
  -r requirements-learning-gpu.lock
.venv-training-gpu-reproduction/bin/python -m pip check
```

The external pip path is specific to this machine; another existing pip supporting `--python` can bootstrap a fresh interpreter elsewhere. Once bootstrapped, the environment's own `python -m pip` works normally. The recreation commands above are equivalent post-bootstrap instructions, rather than a claim that they were the original installation sequence.

The installed wheel includes its required user-space CUDA libraries. This machine already has a working NVIDIA driver; replacing it or installing a system-wide CUDA toolkit is not part of this procedure. The official [PyTorch version instructions](https://pytorch.org/get-started/previous-versions/) list the CUDA 12.4 wheel, and [NVIDIA's compatibility documentation](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html) explains newer-driver compatibility.

## 2. Verify real GPU access

```bash
nvidia-smi
"$MARL_PY" -c 'import torch; print(torch.__version__, torch.version.cuda); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0))'
```

The verified local hardware is an NVIDIA RTX A5500 Laptop GPU with 16 GiB VRAM, compute capability 8.6, and driver `580.178.04`. The driver reports its supported CUDA version; `torch.version.cuda` reports the runtime used by the PyTorch build. Those numbers need not be identical.

The Codex restricted execution sandbox hides the NVIDIA device nodes. Run GPU commands with approved host device access; a sandboxed `nvidia-smi` failure is not proof that the host driver is broken. A normal host terminal can access the GPU when its user has the appropriate device permissions.

The [environment qualification](../../artifacts/task3/gpu-study-v1/environment/fixed-pool/qualification.json) executed real forward passes, backward passes, and optimizer steps for the Human actor, Human critic, Zombie actor, and Zombie critic. Every parameter set changed, losses and gradients remained finite, and the trace recorded 3,850 CUDA kernel events. This is synthetic network qualification, not trained-model competence evidence.

The [final-build GPU/parallel supplement](../../artifacts/task3/gpu-tests/v3/report.json) subsequently passed all 11 cases with no skips. Its [provenance receipt](../../artifacts/task3/gpu-tests/v3/provenance.json) binds the test run to the final production freeze. It checks device retention, CPU/CUDA numerical agreement, actual concurrent workers, frozen weights, both factions' updates, exact same-profile continuation, strict held-out conditions, failure retention, and unavailable-device rejection. Reproduce this correctness check in a new evidence directory with:

```bash
PYTHONPATH=src:. "$MARL_PY" -m tests.task3_gpu.run \
  --profile gpu --output artifacts/task3/gpu-tests/my-check
```

CUDA availability alone does not qualify the model pipeline. The study's runtime receipts must additionally show actual CUDA tensors and kernel activity during collection, optimization, validation, and testing. GPU requests fail explicitly if CUDA is unavailable. The study preparation command checks availability and pins the execution environment; it does not replace the network and end-to-end checks above.

The [CPU qualification](../../artifacts/task3/gpu-cpu-regression-v2/qualification.json) passed all 18 commands with unchanged source pins. These results qualify the documented bounded pipeline; they do not establish learned capability or full-scale release qualification. The full default 1,000-agent/1,800-second profile and optional scaling/mid-world-training-resume profiles remain outside this qualification. Passing suites need not be rerun merely because a paused experiment resumes under the same verified source and environment.

## 3. Prepare candidate 03 from the verified recovery evidence

Preparation completed following the successful verification-only phase. The reviewed [v3 candidate driver](../../artifacts/task3/gpu-study-v1/task3_gpu_study_v3_candidate.py), SHA256 `68640ae7f412b2397ac74f603d5e6e1413101fe7d2510914416fdbc2169cc0b5`, has been applied to `scripts/task3_gpu_study.py`. Its predecessor is preserved at [study_driver_before_compact.py](../../artifacts/task3/gpu-study-v1/study_driver_before_compact.py), SHA256 `ce7cad0ee5b4666bf741b1bd349c8f54c77bd15084754ce6b3804d1818db9132`.

The original open world is reused from `candidate-02/profile/workers-1/episode-00-open`. The interrupted scarce prefix at `candidate-02/profile/workers-1/episode-01-scarce` has no completed-world receipt and cannot be reused as a full world. Recovery collected the same declared case, seed, frozen weights, source and environment in **`candidate-02/profile-recovery-01/episode-01-scarce`**. Its `serial-recovery-01` phase remains **FAIL**, with 1,849.79 active seconds charged: collection completed, but its verifier incorrectly required a populated SQLite `live_state` cache from the memory backend.

The separate `serial-recovery-verification-01` phase **passed**, charged 22.04 seconds, and did not recollect a world or modify the original data. It validated the final runtime envelope and attributes, exact revision/time, and pinned history sidecar. Read-only reconstruction from both the original history and sidecar matched the checkpoint state at revision 20,471 and time 600. Memory-backend histories may legitimately leave `live_state` empty. The immutable [schema-v2 recovery amendment](../../artifacts/task3/gpu-study-v1/candidate-02/serial-recovery-01-amendment.json), SHA256 `21ea8279aecf544381f7e6c6cd6091c683c236111493ec7bb96c3a4292f91fa4`, binds the original collection failure and later verification pass separately. The original two-case declaration and failed receipts remain unchanged.

The earlier [recovery prefix comparison](../../artifacts/task3/gpu-study-v1/candidate-02/recovery-prefix-comparison-v1.json) also passed: all 11,018 recorded policy decisions through 452.5 simulated seconds match the interrupted run across every column, with zero differences. The read-only comparison preserved the original database/WAL hashes, file identity and inventory. The subsequent amendment supplies the separate full-world completion verification.

Any approved diagnostic must finish and the source ledger must be closed before the new execution freeze is recorded. The new candidate retains all earlier failed/probe/recovery/verification/diagnostic costs. Preparation requires the exact original **FAIL** and later **PASS** ledger rows; it verifies complete rollout commits, 600-second checkpoint/history reconstruction, actor/network identity, source/environment/settings, and the amendment chain. It also verifies that both the interrupted prefix and completed recovered files remain intact; only SQLite SHM reader bookkeeping is excluded from stable byte identity where explicitly declared.

The coordinator completed this preparation command; it is shown for the execution record, not for a second launch:

```bash
"$MARL_PY" scripts/task3_gpu_study.py prepare --study "$MARL_STUDY" \
  --carry-from "$MARL_PRIOR" \
  --reuse-driver "$PWD/artifacts/task3/gpu-study-v1/study_driver_before_compact.py"
```

The amendment defaults to `$MARL_PRIOR/serial-recovery-01-amendment.json`; `--recovery-amendment` can name that same verified receipt explicitly. This specialized command references candidate 02's existing split manifest. It does not generate replacement worlds or make a new `candidate-03/splits` directory. It cannot prepare unrelated studies by omitting carry-over. Never erase an old candidate to reset its budget.

The initial candidate distribution is stage 2: 32 agents, 600 simulated seconds, 300-second incubation, and open, scarce-resource, infection, and barrier families. It includes 21 Humans, 11 Zombies, and all eight specialist roles.

Counts are **per family**: 8 training, 4 validation, and 4 test cases produce 32 training, 16 validation, and 16 test worlds. Each partition has distinct world seeds and distinct layout identities. The split manifest records content hashes. Training may read only the training partition. Held-out outcomes must not influence scenarios, hyperparameters, checkpoint selection, or model changes.

All four utility-family probes have already demonstrated the required interactions. Candidate 03 reuses their verified evidence and the exact existing train/validation/test partition; it does not redesign the distribution. If later evidence requires a different distribution or allocation, retain the current evidence and review a concrete new plan. Do not alter split JSON files in place.

The original coordinator used [run_pipeline_v3.py](../../artifacts/task3/gpu-study-v1/run_pipeline_v3.py), SHA256 `cc8375139ec799a2ab7eb9ad60e0f8a5057d511af740f459876891e6e3d2d12e`, and [execution-freeze-v4.json](../../artifacts/task3/gpu-study-v1/execution-freeze-v4.json). That file uses the schema-v3 execution-freeze contract and has SHA256 `cbbc0f69837d31bd8b71411d1cbb4499d25b3db437e7d36e053e53ca0f8110a7`. This **historical fresh-start command** completed preparation/probing/profiling, then stopped on the retained evaluation-cost preflight failure. It requires an absent candidate directory and cannot continue the existing candidate:

```bash
"$MARL_PY" artifacts/task3/gpu-study-v1/run_pipeline_v3.py \
  --freeze "$PWD/artifacts/task3/gpu-study-v1/execution-freeze-v4.json" \
  --freeze-sha256 cbbc0f69837d31bd8b71411d1cbb4499d25b3db437e7d36e053e53ca0f8110a7
```

The runner verifies the exact driver/build, unchanged GPU v3 and CPU v2 passes, the schema-v2 recovery amendment and closed source ledger. The execution freeze also pins the failed collection script and corrected verification script. It refuses an existing candidate 03 at launch, creates fresh initial logs, then retains logs under `candidate-03/pipeline` after preparation creates the candidate. It stops on the first nonzero result, including admission refusal; it performs no automatic repairs or retries. Coordinator overhead is charged separately without double-counting child phases. A later interruption requires explicit review of retained receipts, not rerunning this fresh-start command.

That runner declared `prepare → probe → profile → evaluation-cost → admit → train → validate → freeze → test → install → summarize`. Its original failed phase and runner receipts remain unchanged.

The completed continuation used [run_pipeline_continuation_v1.py](../../artifacts/task3/gpu-study-v1/run_pipeline_continuation_v1.py), SHA256 `414f1e6b8c418ab31ef765ef348d1eaee39981e9856c663256234ccb3e47075e`, and [continue_study_shm_mtime_v1.py](../../artifacts/task3/gpu-study-v1/continue_study_shm_mtime_v1.py), SHA256 `5e0e275885e009142edfbd87888eab78e4d2ed8974b4f1ff347e9c1f44788385`. The wrapper imports the unchanged v3 driver and overrides only reuse verification. The immutable [timestamp amendment](../../artifacts/task3/gpu-study-v1/reuse-shm-mtime-amendment-v1.json), SHA256 `28aaa2a38338afe2e6f0b8f6306a6f9ca1d481f61737250b0379e3f32e4fe553`, permits only the two exact audited SHM modification-time substitutions in memory. Original content hashes, sizes, database/WAL pins, source/environment checks, and inventories remain enforced; the two files' audited inode/ctime identities are also checked. The original reuse receipt is never rewritten.

Independent review passed **63 checks**: [31 executed wrapper checks](../../artifacts/task3/gpu-study-v1/shm-mtime-wrapper-review-v1/report.json), [11 supplemental checks](../../artifacts/task3/gpu-study-v1/shm-mtime-wrapper-supplement-v1/report.json), [8 mocked runner-flow checks](../../artifacts/task3/gpu-study-v1/continuation-runner-review-v1/report.json), and [13 static delegation/environment checks](../../artifacts/task3/gpu-study-v1/continuation-delegation-static-review-v1.json). These qualify the narrow continuation mechanism; they do not add trained-model or evaluation results.

The coordinator ran under [execution-freeze-continuation-v1.json](../../artifacts/task3/gpu-study-v1/execution-freeze-continuation-v1.json), SHA256 `09580f6d5d40ea8fcf19bd4cb081f52515cfca17e84e260b7f4ef55569789afc`. This is its historical executed command from the repository root; **do not launch it again**:

```bash
PYTHONPATH=src:. PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
CUBLAS_WORKSPACE_CONFIG=:4096:8 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
.venv-training-gpu/bin/python -u \
artifacts/task3/gpu-study-v1/run_pipeline_continuation_v1.py \
--freeze artifacts/task3/gpu-study-v1/execution-freeze-continuation-v1.json \
--freeze-sha256 09580f6d5d40ea8fcf19bd4cb081f52515cfca17e84e260b7f4ef55569789afc \
> artifacts/task3/gpu-study-v1/pipeline-continuation-v1.log 2>&1
```

Its [closed execution receipt](../../artifacts/task3/gpu-study-v1/candidate-03/pipeline-continuation-01/status.json) records **FAIL at `admit`**, after evaluation-cost attempt 2 passed all four conditions. Former coordinator PID 817403 exited with code 1; the resource observer also completed and exited. No main-training or subsequent phase launched. The declared order was `evaluation-cost → admit → train → validate → freeze → test → install → summarize`, with stopping on the first failure/refusal. The one reviewed retry required the exact earlier preflight failure and an absent evaluation-cost output directory at entry; no later automatic retry is allowed. Completed collection and both optimizer profiles were reused without repetition. All 12 starting ledger rows, previous failures/candidate costs, charged diagnostics, and new phase/coordinator costs remain preserved under the original limits.

The individual driver commands in sections 4–13 explain the unchanged phase bodies. The recorded wrapper/runner supplied this candidate's continuation checks and ordering; those commands must not substitute for a new approved plan after refused admission.

## 4. Reuse exposure, compare workers, and measure evaluation costs

Explanatory original phase commands; the continuation reused the completed probe/profile and completed evaluation-cost through its wrapper:

```bash
"$MARL_PY" scripts/task3_gpu_study.py probe --study "$MARL_STUDY"
"$MARL_PY" scripts/task3_gpu_study.py profile --study "$MARL_STUDY"
"$MARL_PY" scripts/task3_gpu_study.py evaluation-cost --study "$MARL_STUDY"
```

V3's `probe` phase verifies and reuses all four completed training-case utility probes; it does not rerun them. Their exposure report must show decisions from both species and all declared roles, combat contacts and attacks, infections and conversions, resource interactions, and obstacle-constrained decisions. Obstacle evidence counts actual dynamic movement blockage separately from movement rejections caused by declared barrier geometry; the latter additionally matches the submitted path to an intersected declared barrier. Objects present in a scene and legal candidates present in a menu are not evidence that those mechanisms were exercised.

The completed [candidate 02 probe report](../../artifacts/task3/gpu-study-v1/candidate-02/probe/report.json) passed all six exposure gates over four full 600-second worlds. It recorded 22,547 decisions, 36 infections, 16 conversions, 52 deaths, and 25 cures, with every declared specialist role exercised. Collection took approximately 482 seconds with two workers. This is evidence about the scenario distribution under utility policies; it is not a learned-model result or GPU inference measurement.

The worker comparison uses exactly the predeclared first open and scarce training cases, with identical seeds and frozen actors/critics. It reuses the completed original open run and completed scarce recovery, then collects those same two full worlds with two workers. Biological outcomes and action/decision counts must agree. Comparing equal tiny decision targets is misleading because the collector drains every started world and can overshoot those targets by different amounts.

The [candidate 03 collection record](../../artifacts/task3/gpu-study-v1/candidate-03/profile/collection.json) now contains both completed parallel worlds. Each started with 32 agents and reached 600 simulated seconds. The driver passed its `OUTCOME_KEYS` comparison before starting optimization: `scores`, `actions`, `outcomes`, `role_decisions`, `final_counts`, `all_decisions`, and `learning_decisions` match the corresponding serial run exactly. This comparison concerns those recorded fields; it does not establish byte equality of complete histories. The [final profile report](../../artifacts/task3/gpu-study-v1/candidate-03/profile/report.json) and closed ledger phase are now **PASS**. The intermediate collection record retains its earlier `RUNNING` label; it is not the completion receipt.

| Completed collection | All/learning decisions | Human decisions | Zombie decisions | Worker PID | CUDA events in retained traces |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Open](../../artifacts/task3/gpu-study-v1/candidate-03/profile/workers-2/episode-00-open/episode.json) | 14,422 | 9,563 | 4,859 | 801828 | 661 |
| [Scarce](../../artifacts/task3/gpu-study-v1/candidate-03/profile/workers-2/episode-01-scarce/episode.json) | 14,608 | 9,735 | 4,873 | 801825 | 664 |

Both workers recorded Human and Zombie actor/critic parameters, inputs, and outputs on `cuda:0`. Each episode receipt identifies four trace files and their hashes, one for each actor/critic role; together those retained traces contain 1,325 CUDA kernel events. The measured execution intervals overlap for PIDs 801828 and 801825. The largest recorded per-worker CUDA allocation during collection was 64,418,816 bytes; this is not a measurement of optimizer memory or all device-resident memory.

The separate [early-decision alias diagnostic](../../artifacts/task3/gpu-study-v1/parallel-early-prefix-500-alias-proof-v1.json) compares only the first **500 committed policy-decision rows per world**. Raw comparisons differed, and those failure receipts remain retained. Every differing decoded value was a configured model alias derived from the different absolute artifact locations; the diagnostic verified matching artifact manifests, weight files, and tensor checksums before substituting those exact aliases. All other decoded fields and nondata columns, including chosen actions, then matched. This limited diagnostic does not establish full-world or raw-byte parity.

The serial runs are noncontiguous because of the pause. Serial cost is the **sum of their completed `wall_seconds` values**, never the elapsed span from the original start to recovery finish. This sum excludes worker/network startup and final commit hashing; the new parallel outer stopwatch includes those costs. The report labels their ratio as a conservative cost comparison with different timing inclusion, not a matched end-to-end speedup measurement. Failed prefixes and recovery overhead remain charged in the resource ledger even though they are excluded from this comparison. Paused time is excluded from active experiment usage.

The verified serial collector times are 1,947.19 seconds for open and 1,837.32 seconds for scarce, summing to **3,784.505906 seconds**. The completed parallel pair's outer stopwatch measured **1,968.442593 seconds**, including worker/network startup, checkpoints, commit hashing, and pool exit. Their approximately 1.92 ratio retains the different-timing-inclusion caveat above; it is not a matched end-to-end speedup estimate or an admission result. The failed recovery verifier did not persist its outer collection stopwatch, so that value is explicitly unavailable. The later 22.04-second verification duration cannot replace it. Recorded execution timestamps and commit time are checked against the original failed collection's active interval.

The profiler records collection time, separate Human and Zombie optimizer times, startup/outer overhead, complete histories, peak GPU memory, process identifiers, and overlapping worker execution. Both profile actor/critic pairs must change through actual GPU gradients. Profile weights are separate measurement fixtures; these optimizer steps do not constitute the main eight-update training run. It uses one tensor-library thread and one engine worker per world. Four-worker profiling remains an optional separately reviewed measurement, not part of this revised two-worker procedure.

The completed **Human PPO profile took 3,694.272997 seconds** on 19,298 distinct learning decisions from the two measured worlds. It completed all four epochs without early stopping: 296 actor optimizer steps used 77,192 decision presentations across those epochs; 40 critic steps processed 9,608 team-value targets and 77,192 individual-value targets. Repeated epoch presentations are not additional collected decisions. The fixed [Human profile audit](../../artifacts/task3/gpu-study-v1/human-ppo-profile-review-v1.json) retains the Human receipt snapshot and passed all 18 checks. The final `optimizer-progress.json` and combined profile report now contain both species.

The Human actor and critic parameters, forward inputs/outputs, and gradients were recorded on `cuda:0`. Four retained forward/optimizer trace windows contain 679 CUDA kernel events; this is not a count of every kernel during the full optimization. Recorded peak CUDA allocation was 118,116,864 bytes, and stored numerical diagnostics were finite. The frozen driver compared actor and critic tensor digests before and after the in-process update and recorded that both changed. Updated profiling models and raw gradients were not saved, so the independent audit verifies those recorded assertions and trace files rather than independently comparing updated checkpoint tensors. Neither the profiling updates nor the initial profile actors are the main trained deliverables.

The completed **Zombie PPO profile took 1,841.155775 seconds** on 9,732 distinct learning decisions. All four epochs completed without early stopping: 150 actor steps used 38,928 decision presentations, and 40 critic steps used 9,608 team targets and 38,928 individual targets. Its actor/critic device and gradient receipts identify `cuda:0`; the four verified trace windows contain 679 CUDA kernel events, recorded diagnostics are finite, and peak allocated CUDA memory was 132,447,232 bytes. Both parameter-change flags are true under the same in-process digest check described above. The [Zombie and combined-profile review](../../artifacts/task3/gpu-study-v1/completed-profile-zombie-review-v1.json) passed 16 checks. Combined measured optimization time was **5,535.428772 seconds**.

The next phase's first attempt failed before any evaluation output was created. A [complete reuse audit](../../artifacts/task3/gpu-study-v1/reuse-shm-diagnosis-v1/report.json) found 132 of 134 pins exact and only two existing `rollout.sqlite-shm` modification timestamps changed; both files' hashes and sizes still match. Every durable database/WAL/source/receipt pin and all nine inventories match. The original failed attempt remains charged. SQLite documents the SHM file as shared coordination/cache state rather than database content; WAL files can contain committed data and must remain protected ([SQLite WAL format](https://sqlite.org/walformat.html)). The reviewed continuation in section 3 completed the second attempt using only these two audited timestamp substitutions in memory while retaining every content and inventory check. It did not change timestamps on disk or repeat profiling. The audit does not establish which historical process touched the sidecars.

`evaluation-cost` exports the **unchanged frozen profile actors** and evaluates all four conditions—utility reference, Human versus utility, Zombie versus utility, and learned pair—on the same two **training** cases. The evaluation API labels these eight worlds `development` and retains their training-origin provenance. Every world covers 600 simulated seconds with two workers; learned inference must show actual CUDA activity and overlap, while utility behavior remains CPU rules. This phase measures inference-only cost without training critics. It does not access validation/test cases or measure final trained-policy quality.

Each condition records its outer wall time, actual retained storage and species-specific policy-decision counts. Training-world projection uses the conservative observed focal count across applicable utility and learned opponents as well as the neural training profile; a Human-only or learned-pair-only count can understate the cost of Zombie updates.

The [completed cost report](../../artifacts/task3/gpu-study-v1/candidate-03/evaluation-cost/report.json), SHA256 `cac5da996ffa6bec7f7da371ee7f59e1c82958bb6f50b9dfa27054b2f8d0e6ce`, is **PASS** for all eight worlds. Each condition used two overlapping workers on the same open/scarce training cases, with 32 initial agents and the full 600 simulated seconds. The table reports actual outer time and retained study-byte growth for each pair:

| Condition and report | Pair seconds | Retained GiB | Actual neural roles on `cuda:0` | CUDA events in retained trace windows |
| --- | ---: | ---: | --- | ---: |
| [Utility reference](../../artifacts/task3/gpu-study-v1/candidate-03/evaluation-cost/utility-reference/report.json) | 235.040423 | 1.189 | None; CPU utility rules | 0 |
| [Human versus utility](../../artifacts/task3/gpu-study-v1/candidate-03/evaluation-cost/human-vs-utility/report.json) | 1,091.432492 | 3.879 | `opponent/Human` | 496 |
| [Zombie versus utility](../../artifacts/task3/gpu-study-v1/candidate-03/evaluation-cost/zombie-vs-utility/report.json) | 282.155586 | 1.322 | `opponent/Zombie` | 490 |
| [Learned pair](../../artifacts/task3/gpu-study-v1/candidate-03/evaluation-cost/learned-pair/report.json) | 1,878.754894 | 4.794 | `opponent/Human`, `opponent/Zombie` | 986 |

Here “learned pair” is the condition name for the neural actor architecture: these measurements used the **initial frozen profile weights**, not the in-memory PPO-updated weights or final trained actors. No critics or optimization ran in these inference-only worlds. The [independent cost-receipt audit](../../artifacts/task3/gpu-study-v1/evaluation-cost-receipt-audit-v1/report.json) passed completion, case/policy identity, species-count, role/device, trace, and overlap checks for all four conditions. Kernel counts cover retained trace windows, not every kernel in the worlds. These measurements establish cost and execution behavior, not trained-policy quality, convergence, or held-out performance.

## 5. Admit the complete study against the budget

```bash
"$MARL_PY" scripts/task3_gpu_study.py admit --study "$MARL_STUDY"
```

The approved envelope remains **eight active experiment hours, 150 GiB retained study data across all candidates, and at least 100 GiB free workspace disk**. Earlier failures, recovery, diagnostics, exposure/profiling, evaluation-cost runs, coordinator overhead, checkpoints, validation, and sealed-test histories all count. Paused wall time does not count; completed and interrupted active work does.

Admission projects eight alternating updates and **16 validation +16 test worlds for each of four conditions: 128 final evaluation worlds**. Each condition uses its actual inference-only measurement, scaled to 16 two-worker waves. Training uses both measured PPO rates, conservative focal decision minima and complete-wave rounding. Raw storage after optimization and per-condition inference storage remain in the projection; no hypothetical compression saving is deducted. The receipt includes a 1.5 safety factor and explicit eight-checkpoint reserves of 256 MiB and 60 seconds each.

The [formal admission receipt](../../artifacts/task3/gpu-study-v1/candidate-03/admission.json), SHA256 `689a9cc38367328599f7041b55e25454375222b00bb246b4802db77d0d43e538`, is **REFUSED** on all three checks: active-time allocation, retained-data allocation, and free-disk reserve. The continuation stopped before main training. The [closed admission summary](../../artifacts/task3/gpu-study-v1/admission-summary-closed-v1.json), SHA256 `668b2f760a6c9f7dbde5beabb072ab75155d8834068471903ec18ecab4b89ffd`, and [independent arithmetic audit](../../artifacts/task3/gpu-study-v1/independent-completed-admission-audit-v1.json) retain the exact measurements and calculations:

| Allocation component | Active hours | Retained GiB |
| --- | ---: | ---: |
| Already used, including carried costs and final coordinator overhead | 4.77 | 40.89 |
| Projected remaining original study | 58.29 | 615.52 |
| Required total, used plus remaining | 63.06 | 656.41 |
| Approved total limit | 8.00 | 150.00 |

The closed snapshot has **340.50 GiB free disk**. Retaining the projected remaining data while preserving the required 100 GiB free reserve needs approximately **375.03 GiB additional free capacity**. The rounded proposal for the unchanged full scope is **64 total active hours, 657 GiB retained data, and 376 GiB additional free capacity**. This is a planning proposal, not an approved allocation or a guarantee of completion. No compression savings are assumed.

Opponent-specific decision counts materially changed the training projection: the smallest observed Human neural-policy count was 6,750 decisions per world, requiring two complete worlds per Human update; Zombie versus utility supplied only 1,313 in the limiting world, requiring eight worlds per Zombie update for the 8,192 target. Four updates per species therefore project **40 training worlds**, followed by the unchanged **128 final evaluation worlds**. The receipt includes the 1.5 safety factor and eight-checkpoint reserve described above. It measures only two initial-policy layouts and one PPO profile per species; future policies, other layouts, and final audits/demonstrations can cost differently. Final independent tensor/checkpoint audits, installation, and runtime/GUI demonstrations are not separately measured projection line items. The earlier [training-only resource floor](../../artifacts/task3/gpu-study-v1/profile-resource-audit-v1/report.json) remains historical preliminary evidence, not the final allocation estimate.

Main training did not start because the resource gate failed. The user subsequently approved the smaller local pilot in the linked resource plan. Candidate 03 retains this refused admission; a new candidate will enforce the selected four-update scope and 22-hour/213-GiB total limits. Do not delete unsuccessful histories, shorten worlds, or silently extend the allocation to turn an incomplete run into a successful report.

The [post-run source-integrity receipt](../../artifacts/task3/gpu-study-v1/resumed-study-source-integrity-v1.json) passed with the qualified sources and user's master plan unchanged. The [continuation resource observer](../../artifacts/task3/gpu-study-v1/resource-observation-04/summary.json) is completed; the closed snapshots above describe retained measurements, not a still-running job.

## 6. Train both models

```bash
"$MARL_PY" scripts/task3_gpu_study.py train --study "$MARL_STUDY"
```

The demonstration uses MAPPO with GAE, hidden size 128, up to 128 neutral action candidates, learning rate `3e-4`, PPO clip `.2`, rollout target 8,192, up to four PPO epochs, sequence length 32, burn-in 16, minibatch 256, and initialization seed `20261129`. The objective has `alpha=.25`, `eta=.5`, and no opponent-population penalty.

The study driver requests eight alternating completed updates: four Human updates and four Zombie updates. For each update it raises the cumulative decision target to `actual_decisions + 8192`, then continues from the previous completed-update checkpoint. At least 65,536 learning-faction decisions are required if all eight updates complete. Actual work can be larger because complete worlds drain.

The budget counts decisions by the currently learning faction, not all decisions and not 8,192 decisions per agent. Inspect `decisions_by_species`, `updates_log`, actor/critic optimizer steps, losses, full-distribution KL, gradient norms, and the recorded parameter changes. Exporting two directories is insufficient evidence that both species trained. The coordinator stops on interruption and never adds `--resume` automatically. The general training implementation supports completed-update continuation with an audited closed attempt, unchanged pins, remaining allocation, and `--resume`; its earlier failure and consumed resources remain recorded. This candidate's current wrapper exposes no `--resume` option: another failure would require a separately reviewed continuation, not repeating its command.

Run long commands in a terminal session that remains open, and retain their output in a new log file. The study writes `ledger.json` at phase boundaries and `training/metrics.json` after each completed update. A long collection may therefore be healthy without a new optimizer log entry. A world's `episode.json` and `rollout-commit.json` appear only after it completes; growing SQLite/WAL files alone are not completion evidence. Do not change pinned source files, recipes, split files, or environment versions while a study is running.

Collection uses frozen behavior weights for each world. The learner updates after collection completes. Fresh on-policy trajectories are generated as training progresses; arbitrary old simulation histories are not relabeled as fresh PPO training data.

## 7. Understand checkpoints and continue safely

A training checkpoint contains both actors, both critics, optimizer states, random states, opponent league, scenario/settings identities, and executable/environment pins. It is written after a completed optimizer update and completed worlds. `latest_checkpoint.json` points to that immutable checkpoint directory.

For an independently planned CLI study from section 14, the cumulative continuation form is:

```bash
"$MARL_PY" -m zombie_sim.cli marl train "$MARL_NEW_ROOT/recipe.json" \
  --output "$MARL_NEW_ROOT/training" \
  --resume "$MARL_NEW_ROOT/training/latest_checkpoint.json" \
  --decisions "<larger-cumulative-target>"
```

Replace the placeholder with the declared cumulative number; do not run it literally. **Do not use this low-level command to bypass the current study's ledger/admission gate.** The specialized study driver performs its own progression and preserves the eight-update budget. Extending beyond the approved study is a new allocation.

Exact continuation requires the same source, scenario distribution, device, worker count, numerical profile, optimizer settings, and seed configuration. A CPU smoke checkpoint cannot be resumed as this GPU study. Changing the world horizon, moving to a new curriculum stage, or switching workers is not exact resume. Mid-world training resume is not implemented; after interruption, retain the failed attempt and restart from the last completed update under the supported recovery procedure.

## 8. Validate four fixed conditions

```bash
"$MARL_PY" scripts/task3_gpu_study.py validate --study "$MARL_STUDY"
```

The final checkpoint is declared in advance for this pipeline demonstration. There is no search for the luckiest checkpoint or seed. The four conditions are:

| Condition | Human policy | Zombie policy |
| --- | --- | --- |
| Utility reference | Historical utility | Historical utility |
| Human focal | Learned Human | Historical utility |
| Zombie focal | Historical utility | Learned Zombie |
| Learned pair | Learned Human | Learned Zombie |

All four conditions use the same 16 validation worlds. Learned neural inference uses CUDA; independent worlds use two workers. Utility policies are CPU rules and do not acquire CUDA kernels by being part of a GPU study.

Candidate 03's recipe references **candidate 02's split manifest**; there is no new `$MARL_STUDY/splits/manifest.json`. The driver resolves this reference. Independent CLI evaluation examples appear in section 14. Omitting a species artifact uses its historical utility model. Every evaluation needs a fresh output directory. A `PASS` report means the declared worlds completed successfully; it does not mean the model beat utility.

## 9. Freeze the conditions, then evaluate the sealed cases

```bash
"$MARL_PY" scripts/task3_gpu_study.py freeze --study "$MARL_STUDY"
"$MARL_PY" scripts/task3_gpu_study.py test --study "$MARL_STUDY"
```

The driver freezes a separate selection receipt for each condition. A receipt binds both effective policies, learned artifact hashes, opponent identity, validation evidence, split identity, and execution profile. The utility reference has no learned artifact but still has a pinned condition. A jointly selected Human/Zombie pair is not interchangeable with a Human-versus-utility test.

Sealed evaluation runs each condition once on the 16 test cases: 64 complete held-out worlds in total. Failed worlds remain in the report and retained history. Test results cannot trigger checkpoint replacement or scenario redesign within this study.

## 10. Read the results at the right level

```bash
"$MARL_PY" scripts/task3_gpu_study.py summarize --study "$MARL_STUDY"
```

Read execution readiness and behavioral outcomes separately. Execution evidence covers actual CUDA kernels, concurrent workers, finite optimization, complete histories, immutable artifacts, and correct continuation. Behavioral reports cover integrated and final species populations, original-identity survival, conversions, deaths, actions and their outcomes, resource use, and role exposure.

The cohort score integrates current-species population over the declared horizon and adds the weighted terminal fraction. Original-Human survival and current Zombie population answer different questions after conversion. Report both.

One initialization seed and 16 held-out worlds per condition support a pipeline demonstration with descriptive outcomes. They do not establish robust policy superiority, convergence, or cooperation. The proposed capability gate in the model guide additionally needs a meaningful cohort effect, a calibrated paired interval, an individual-survival guard, and independent training-seed replication. A spatial cluster is not by itself evidence of beneficial cooperation.

## 11. Save and load the actors

Each actor directory contains a manifest and tensor-only weights. Its identity pins the species, architecture, representation, source dependencies, checksums, and inference settings. Actor exports are portable across supported execution devices. They are distinct from training checkpoints: actor files alone do not contain the critic, optimizer, league, and random states needed for exact continuation.

Explicit GPU loading in Python is:

```python
from zombie_sim.marl.model import MARLModel

human = MARLModel.load(
    "/absolute/path/to/human-actor",
    parameters={"device": "cuda:0"},
)
zombie = MARLModel.load(
    "/absolute/path/to/zombie-actor",
    parameters={"device": "cuda:0"},
)
```

Leaving out the device override loads the portable export on CPU. Keep the complete actor directory intact; modifying its weights does not redefine an installed model ID. Preserve the GPU environment record with experimental results even though deployment can use another supported device.

## 12. Install and enable the models in the framework

This section is a deployment procedure for the future final actors. The final-actor runtime/CUDA, conversion/reload and GUI demonstrations have not completed. Prepared demonstration scripts and correctness fixtures are not a substitute for those results.

```bash
"$MARL_PY" scripts/task3_gpu_study.py install --study "$MARL_STUDY"
ZOMBIE_SIM_PYTHON="$MARL_PY" ./simulate --workspace runs/marl-gpu-study gui
```

Alternatively, install one actor explicitly:

```bash
"$MARL_PY" -m zombie_sim.cli marl install /absolute/path/to/human-actor \
  --label "GPU pipeline study · Human"
```

In the GUI, choose the installed Human and Zombie entries under **Configuration → Decision models**, validate the scenario, and launch. The installation result supplies immutable registry IDs for the `human_model` and `zombie_model` scenario fields. Per-agent assignments can include explicit model parameters in Advanced JSON.

There is no global GUI device selector. Installing a model does not force every deployment to use GPU. Explicit runtime device parameters must be verified for the intended assignment and conversion path; conversion starts a new Zombie controller from the scenario's Zombie assignment. This guide's measured deployment section will state the device actually used.

For a Python simulation, configure each species' default behavior explicitly so converted Humans also receive the CUDA Zombie assignment:

```python
import json
from pathlib import Path
from zombie_sim.engine import Simulation
from zombie_sim.marl.execution import configure_execution
from zombie_sim.marl.registration import install_behavior_model
from zombie_sim.policies import create_model

configure_execution("cuda:0", cpu_threads=1)
installed = json.loads(Path("/absolute/path/to/study/installed.json").read_text())
human_cuda = install_behavior_model(
    create_model(installed["Human"]["model_id"], {"device": "cuda:0"}), "Human"
)
zombie_cuda = install_behavior_model(
    create_model(installed["Zombie"]["model_id"], {"device": "cuda:0"}), "Zombie"
)

# Start with an otherwise valid scenario and retain the same catalog on reload.
scenario["human_model"] = human_cuda["model_id"]
scenario["zombie_model"] = zombie_cuda["model_id"]
simulation = Simulation(scenario, workers=1, history_path="gpu-runtime.sqlite")
try:
    simulation.advance_until(simulation.horizon, return_snapshot=False)
finally:
    simulation.close()
```

Replace the example study path, use the catalog from step 1, and supply a valid `scenario` dictionary. `installed.json` is produced by the preceding study `install` command. Remove or deliberately update any existing per-agent `model_assignment` overrides, since they take precedence over the species defaults. `install_behavior_model` records a configured behavior alias in the catalog; the portable actor itself remains usable on CPU. For multiprocessing, put execution inside an `if __name__ == "__main__":` guard.

The launcher can reuse an existing service for a workspace. Changing `ZOMBIE_SIM_PYTHON` affects a newly started service; it does not replace the interpreter of one already running. Use the normal service stop/restart controls when changing environments. The catalog path must be inherited by the service and its workers.

Ordinary simulations use fixed weights. They update the world and private recurrent memory but do not optimize the model. Further learning requires training, validation, export, and installation of a new immutable artifact.

## 13. Preserve and relocate the experiment

Retain the split and study manifests, recipes, all completed and failed histories, behavior artifacts, catalog, exported actors, checkpoints, selections, evaluation reports, GPU traces, resource receipts, and environment lock. A recoverable training history needs the behavior versions that actually produced its decisions, not just the newest actor.

Catalog and checkpoint references may contain absolute paths. A copied folder is not automatically a verified relocation. Restore references through supported installation/recovery procedures and revalidate hashes before using it. Exact runtime checkpoints also pin the executable framework build.

## 14. Start an independent future GPU study with the general CLI

Use this route for a new independent experiment, not to resume candidate 03 or replace a refused admission. The general implementation is [marl/cli.py](../../src/zombie_sim/marl/cli.py); its `marl prepare` command is different from the specialized `scripts/task3_gpu_study.py prepare` command. These examples have not been executed as an additional study.

First declare the objective, cases, training-seed replicates, update/decision target, checkpoint-selection rule and resource allocation. Measure representative complete training and inference workloads before approving a large run. The general CLI has dependency/device checks and a configurable free-disk floor, but **does not implement the current study's eight-hour/150-GiB admission guard**. An independent run needs its own recorded budget and monitoring. Increasing `--decisions` alone is not a guarantee of convergence or balanced updates.

**Create distinct partition files and a GPU recipe.** Choose a fresh output root and retain a separate catalog:

```bash
export MARL_NEW_ROOT="$PWD/artifacts/task3/my-independent-gpu-study"
export ZOMBIE_MARL_CATALOG="$MARL_NEW_ROOT/catalog.json"
"$MARL_PY" -m zombie_sim.cli marl prepare \
  --output "$MARL_NEW_ROOT/splits" --stage 2 \
  --train-count 8 --validation-count 4 --test-count 4

"$MARL_PY" - <<'PY'
import json
import os
from pathlib import Path
from zombie_sim.marl.config import MARLConfig
from zombie_sim.marl.experiments import ScenarioSplits

root = Path(os.environ["MARL_NEW_ROOT"]).resolve()
splits = ScenarioSplits(root / "splits/manifest.json")
training_cases = splits.load("train", purpose="training")
settings = MARLConfig(
    device="cuda:0", env_workers=2, cpu_threads=1,
    species="both", seed=20261201,
    decisions=65536, rollout=8192, epochs=4,
    alpha=.25, eta=.5, min_free_bytes=100 * 1024**3,
)
recipe = {"scenario": training_cases[0]["scenario"],
          "splits": "splits/manifest.json", "marl": settings.to_dict()}
with (root / "recipe.json").open("x") as stream:
    json.dump(recipe, stream, indent=2)
    stream.write("\n")
PY
```

Counts are per family. Stage 2 creates the moderate 32-agent/600-second cases; stage 0 is a small pipeline check. Split generation is deterministic: repeating the same stage/count options reproduces the same case set in new files, not a new independent set of layouts. A new network seed is a training replicate, not a different test distribution. The supplied [smoke.toml](../../training/task3/smoke.toml) and [ippo-smoke.toml](../../training/task3/ippo-smoke.toml) are tiny CPU checks; overriding their device does not enlarge their scenarios or decision budget.

**Train and inspect both species.** After the independent resource plan is accepted, the command is:

```bash
"$MARL_PY" -m zombie_sim.cli marl train "$MARL_NEW_ROOT/recipe.json" \
  --output "$MARL_NEW_ROOT/training" --device cuda:0 --env-workers 2

"$MARL_PY" - <<'PY'
import json
import os
from collections import Counter
from pathlib import Path

metrics = json.loads((Path(os.environ["MARL_NEW_ROOT"]) / "training/metrics.json").read_text())
print("updates by species:", dict(Counter(row["species"] for row in metrics["updates_log"])))
print("learning decisions:", metrics["decisions_by_species"])
print("actors:", metrics["artifacts"])
print("checkpoint:", metrics["checkpoint"])
PY
```

The recipe's 65,536-decision target is an example starting allocation, not a trained-capability threshold. Whole-world overshoot means this general command does not promise exactly eight updates or four per species. Check actual update counts, actor/critic steps, finite diagnostics and CUDA receipts. If the predeclared plan requires further updates, use a larger cumulative target with the completed checkpoint as shown in section 7; do not train on the held-out results. Multiple independent initialization seeds and adequately powered paired comparisons belong in a more thorough capability study.

**Validate the four conditions with frozen actors.** Extract their actual paths from the training receipt:

```bash
MARL_HUMAN=$(
  "$MARL_PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["artifacts"]["Human"])' \
    "$MARL_NEW_ROOT/training/metrics.json"
)
MARL_ZOMBIE=$(
  "$MARL_PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["artifacts"]["Zombie"])' \
    "$MARL_NEW_ROOT/training/metrics.json"
)

(
  set -e
  for condition in utility-reference human-vs-utility zombie-vs-utility learned-pair; do
    actor_args=()
    case "$condition" in
      human-vs-utility) actor_args=(--human "$MARL_HUMAN") ;;
      zombie-vs-utility) actor_args=(--zombie "$MARL_ZOMBIE") ;;
      learned-pair) actor_args=(--human "$MARL_HUMAN" --zombie "$MARL_ZOMBIE") ;;
    esac
    "$MARL_PY" -m zombie_sim.cli marl evaluate "${actor_args[@]}" \
      --splits "$MARL_NEW_ROOT/splits/manifest.json" --partition validation \
      --device cuda:0 --env-workers 2 --cpu-threads 1 --opponent "$condition" \
      --output "$MARL_NEW_ROOT/validation/$condition"
  done
)
```

These commands use the general evaluator's default objective, matching this example's `alpha=.25`, `eta=.5`, zero opponent penalty and other default reward settings. For a different objective or other custom evaluation settings, call `evaluation.evaluate(..., settings=your_config, split="validation", opponent=condition)` explicitly; the CLI does not accept a training recipe or all reward fields on `evaluate`. Keep training and evaluation objectives consistent.

**Freeze each validated condition before opening tests.** The API supports an explicit empty policy mapping for the utility reference and partial mappings for each focal condition:

```bash
"$MARL_PY" - <<'PY'
import json
import os
from pathlib import Path
from zombie_sim.marl.execution import configure_execution
from zombie_sim.marl.tuning import freeze_selection

root = Path(os.environ["MARL_NEW_ROOT"]).resolve()
actors = json.loads((root / "training/metrics.json").read_text())["artifacts"]
conditions = {"utility-reference": (), "human-vs-utility": ("Human",),
              "zombie-vs-utility": ("Zombie",), "learned-pair": ("Human", "Zombie")}
for condition, species in conditions.items():
    report = json.loads((root / "validation" / condition / "report.json").read_text())
    settings = report["settings"]
    configure_execution(settings["device"], settings["cpu_threads"])
    policies = {kind: {"artifact": actors[kind]} for kind in species}
    freeze_selection(
        root / "selections" / (condition + ".json"),
        artifacts={kind: actors[kind] for kind in species},
        split_manifest=root / "splits/manifest.json", settings=settings,
        validation=[report], baselines=["utility-reference"],
        policies=policies, opponent=condition,
    )
PY
```

Failed or incomplete validation cannot produce a valid strict selection. Keep these selected actor files immutable. Then run each corresponding sealed condition once:

```bash
(
  set -e
  for condition in utility-reference human-vs-utility zombie-vs-utility learned-pair; do
    actor_args=()
    case "$condition" in
      human-vs-utility) actor_args=(--human "$MARL_HUMAN") ;;
      zombie-vs-utility) actor_args=(--zombie "$MARL_ZOMBIE") ;;
      learned-pair) actor_args=(--human "$MARL_HUMAN" --zombie "$MARL_ZOMBIE") ;;
    esac
    "$MARL_PY" -m zombie_sim.cli marl evaluate "${actor_args[@]}" \
      --splits "$MARL_NEW_ROOT/splits/manifest.json" --partition test \
      --selection "$MARL_NEW_ROOT/selections/$condition.json" \
      --output "$MARL_NEW_ROOT/test/$condition"
  done
)
```

Test execution inherits the frozen condition label, CUDA device and worker profile from its selection receipt. Compare completed reports using the cohort and individual-survival measures in section 10, retain failures, and use sections 11–12 to inspect/load/install the resulting immutable actors. Do not rerun sealed conditions to choose a better outcome.

The general Python training entry point is `trainer.train(scenario, output, settings, resume=checkpoint_or_none)`. Direct `train`/`evaluate` API calls with multiple workers must live in an importable script with an `if __name__ == "__main__":` guard, not an interactive/stdin process. The recipe-writing, metrics-reading and selection-freezing snippets above do not spawn world workers. To run the general examples on CPU, use a compatible CPU environment and set `device="cpu"` consistently when declaring the run; this does not permit exact resume of an existing CUDA checkpoint.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `nvidia-smi` fails in restricted execution | Repeat the read-only diagnostic with host device access; distinguish sandbox visibility from a driver failure. |
| `torch.cuda.is_available()` is false | Check the interpreter path and `torch.__version__`; a `+cpu` wheel cannot use CUDA. |
| GPU requested but evaluation appears idle | Inspect recorded placement and kernel traces, not just the requested device or a single utilization snapshot. |
| CUDA out of memory | Preserve the failed attempt and inspect per-process peak memory. Changing workers or minibatch changes the execution/training profile and requires a new declared run where exact resume rejects it. |
| More workers are slower | Compare the same complete-world workload; small recurrent models, process startup, CPU simulation, and history writes can dominate. |
| Only one actor is marked trained | Inspect species update counts. A tiny total decision target can finish after the first faction update. |
| Checkpoint source or environment mismatch | Restore the pinned runtime for exact continuation; do not weaken checks or present a new run as exact resume. |
| Sealed selection mismatch | Use the matching condition, artifacts, opponents, splits, and execution profile. Do not remove the guard. |
| GUI cannot import PyTorch or cannot find an actor | Verify its running service interpreter, inherited catalog path, and retained artifact directory. |
| Resource admission fails | Keep the measured report and request a revised allocation or study scope before launching more work. |
