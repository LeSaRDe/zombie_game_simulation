# GPU and parallel execution qualification

This record separates verified software behavior from the moderate training study and from claims about learned competence. The final-build GPU supplement and CPU regression both pass. The resumed study has completed collection and optimizer profiling, but has not yet supplied the main trained actors and their evaluation results. This document must not be read as a completed-study or capability certificate.

**Final measurement status:** both full neural collection worlds and both four-epoch CUDA PPO profiles passed. Evaluation-cost attempt 2 completed **all eight worlds across four conditions**, with independent receipt/trace verification. **Resource admission is REFUSED** for time, retained data, and free disk; the continuation stopped before main training, and no coordinator or observer remains active. The original timestamp-preflight failure remains FAIL and charged. Main eight-update training, final Human/Zombie actors, validation, sealed testing, installation, and runtime/GUI demonstrations remain incomplete. Cost measurements use initial frozen profiling policies and do not establish trained-model performance.

**User-requested pause, November 29, 2026, 23:37 UTC:** all study processes exited. Completed evidence is preserved; main training and evaluation remain unstarted. The [resume handoff](../../prompts/task_3_gpu_resume_handoff.md) records the exact code, partial world, resource usage, and recovery requirements.

**Resumed at the user's request:** the fresh scarce-world collector completed 600 simulated seconds and 14,608 decisions. Its original postcollection verification phase remains **FAIL** because it incorrectly required a SQLite live-state cache row from a memory-backend simulation. The [independent persistence diagnosis](../../artifacts/task3/gpu-study-v1/recovery-persistence-diagnosis-v1.json) reconstructs the authoritative history and checkpoint sidecar at revision 20,471, time 600; both exactly match the checkpoint state. The corrected verifier passed [17 independent checks](../../artifacts/task3/gpu-study-v1/corrected-recovery-review-v1/report.json), then produced a [separate passing verification receipt](../../artifacts/task3/gpu-study-v1/candidate-02/serial-recovery-01-amendment.json) without recollecting the world. This does not alter the failed phase or certify main training.

The [current handoff](../../prompts/task_3_gpu_study_handoff.md) preserves the stopped state, and the [resource decision proposal](../../prompts/task_3_gpu_resource_revision.md) gives the independently checked full-scope and smaller-pilot options. Neither revised option has been authorized.

The approved scope is recorded in the [execution plan](../../prompts/task_3_gpu_parallel_execution_plan.md). The [training guide](GPU_TRAINING_GUIDE.md) explains the commands and workflow. The earlier [CPU qualification](QUALIFICATION.md) remains a historical record for its own build.

## Build and independent test provenance

The final GPU-qualified production build is:

`f54706152118d9321ceb8495923bb2031c2d1097a5da3762ce25ece527a2fa4f`

Its [production freeze v3](../../artifacts/task3/gpu-study-v1/production-freeze-v3.json) has SHA256 `b08e4aef47b73022bdb67f5f48c19db227da9fdd208e1b2017705e3591440fb4`.

The supplemental GPU tests were independently authored and frozen before production implementation. Their [freeze manifest](../../tests/task3_gpu/freeze.json) has SHA256 `e3722561da13e9b72f7d20712fe9adf93fe28052b19ac3f5e17748693a2869b9`. Implementers received the [interface contract](../../tests/task3_gpu/CONTRACT.md), then inspected the assertions only after the first production freeze. The same assertions were used for attempts v1, v2, and v3. The original Task 3 suite was retained.

The final [GPU report](../../artifacts/task3/gpu-tests/v3/report.json) records **11/11 passing cases, zero skips**. Its SHA256 is `a2f943c6bbeb935afb668ea6a4e18ecb65a576c3ff8baa6e2758862f6fc7d525`. The independent [completion provenance](../../artifacts/task3/gpu-tests/v3/provenance.json) confirms that production files still matched the freeze when testing finished.

## Actual hardware and environment

The isolated interpreter is `.venv-training-gpu/bin/python`: Python 3.12.3, PyTorch `2.5.1+cu124`, CUDA runtime 12.4, and cuDNN 9.1. The GPU is an NVIDIA RTX A5500 Laptop GPU with 16 GiB VRAM and compute capability 8.6; the recorded driver is `580.178.04`. The [GPU dependency lock](../../requirements-learning-gpu.lock) and [installation records](../../artifacts/task3/gpu-study-v1/environment/torch-install.json) preserve the Python package environment. The existing CPU environment and system driver were not replaced.

Sandboxed device discovery originally failed because the GPU device nodes were unavailable there. Host execution successfully accessed the GPU. The [network environment qualification](../../artifacts/task3/gpu-study-v1/environment/fixed-pool/qualification.json) records actual forward/backward/optimizer operations for Human and Zombie actors and critics: all losses and gradients were finite, all four parameter sets changed, and parameters/gradients were on `cuda:0`. Its trace contains **3,850 CUDA kernel events** and reports **89,588,224 bytes** peak allocated CUDA memory. Those numbers describe the synthetic qualification workload, not the moderate study's peak memory or throughput.

The [CUDA trace](../../artifacts/task3/gpu-study-v1/environment/fixed-pool/cuda-network-trace.json) has SHA256 `4a3adc093a042b900d52ea10314459c3d4dd2fbe64a596256aa68b5b32f4cc47`. Availability flags alone were not counted as proof of execution.

## What the final GPU supplement verifies

| Verified behavior | Evidence exercised |
| --- | --- |
| Actual inference placement | Independent forward hooks observe actor parameters, inputs, and outputs on CUDA during collection and evaluation. CPU-default reloads cannot satisfy these assertions. |
| Real actor and critic updates | Both species receive optimization updates; actor and critic parameters change; gradients and optimizer activity execute on CUDA with retained kernel traces. |
| Parallel complete worlds | Two distinct worker PIDs have overlapping measured execution intervals. Each neural world records actual CUDA placement and kernel events. |
| Equal-workload consistency | The same declared cases produce matching same-device outcome metrics and controller lifetimes with one and two environment workers. This is a correctness comparison, not a speedup claim. |
| Frozen behavior | Collection leaves supplied actor and critic weights unchanged, and the fixture exercises conversion while preserving controller accounting. |
| Numerical and deterministic pooling behavior | CPU/CUDA actor probabilities and hidden states, plus critic spatial outputs and input/parameter gradients, agree within `atol=1e-5`, `rtol=1e-4`. State-dictionary keys remain compatible. |
| Portable actor artifacts | Saved tensors are CPU-portable; artifact parameters do not bake in a device. Explicit CUDA reload and default CPU reload work. Same-device decisions survive serialization. |
| Exact completed-update continuation | Resumed and uninterrupted GPU runs match actors, critics, optimizer state, RNG state, and relevant counters. The preceding checkpoint remains unchanged. |
| Failure handling | An invalid CUDA device does not produce a passing fallback run. Parallel evaluation retains failed cases in the declared order. |
| Sealed condition integrity | Matching validation-selected conditions are accepted. Changed opponent policies, actor artifacts, condition labels, device, or worker profile are rejected as applicable. |
| CLI execution controls | Evaluation exposes `--device` and `--env-workers`. |

The correctness fixtures are deliberately small. They do not substitute for the moderate 32-agent, 600-second study. CPU simulator work—event scheduling, geometry, histories, and rule-based utility policies—continues to run on CPU. GPU qualification covers neural computation; it does not claim a CUDA implementation of every simulator operation or a measured speed advantage.

## Retained failures and their corrections

| Retained attempt | Cause, correction, and verification |
| --- | --- |
| [Initial CUDA network diagnostic](../../artifacts/task3/gpu-study-v1/environment/check_cuda.log) | Deterministic PyTorch rejected `adaptive_avg_pool2d_backward_cuda`. For the critic's fixed 8×8-to-4×4 pooling, the execution layer uses the equivalent disjoint 2×2 average pool on CUDA. Determinism was preserved. The environment qualification and frozen spatial-value/gradient test pass. |
| [GPU supplement v1](../../artifacts/task3/gpu-tests/v1/report.json): 10 passes, 1 failure | Serial evaluation encountered a process-global registry conflict when identical artifact content appeared at different paths in separate study catalogs. The registry now accepts a verified equivalent artifact location while retaining pin/species/version/picker-metadata checks. The unchanged [v2 suite](../../artifacts/task3/gpu-tests/v2/report.json) and final v3 suite pass all 11 cases. The v1 failure was not rewritten as a pass. |
| [First moderate probe interruption](../../artifacts/task3/gpu-study-v1/candidate-01-probe-interruption.json) | The incomplete performance probe was stopped before a scoped collector serialization repair. Its partial histories remain retained. It is not a completed world, a failed resource admission, or a training/evaluation result. |
| [Scarce recovery verification](../../artifacts/task3/gpu-study-v1/candidate-02/profile-recovery-01/run-status.json) | Collection completed, but the verification script assumed that `history.sqlite.live_state` must contain the final state. The collector's memory backend retains durable commits while that SQLite-backend cache remains empty. The separately reviewed verification-only phase passed in 22.04 seconds, checking the final checkpoint, both reconstructed ledger states, collection metadata, CUDA traces, and preservation of the interrupted and completed data. The original script, failed ledger row, and outputs remain intact. |
| Frozen supplemental-harness cleanup warning | One conversion assertion short-circuits a SQLite row generator inside the open database context; later generator finalization emits an ignored closed-database warning. The assertion itself completes while the connection is open. Frozen assertions were preserved, and the warning is recorded in each final provenance note. |

The underlying GPU/parallel fixes also restore the configured device when loading frozen behavior, support spawned CUDA collection workers, and parallelize evaluation with stable failure accounting. These fixes are exercised by actual execution rather than only source inspection.

## Collector performance repair and scope of its evidence

The collector previously materialized the entire serialized world repeatedly when it needed only current agents and selected critic fields. The repair reads the existing committed world view and requested collections. No engine, rule, ontology, or actor representation was changed.

The [prefix parity record](../../artifacts/task3/gpu-performance-prefix-v2/parity.json) verifies exact equality for **212 events, 54 policy decisions, 7 population records, 32 controllers, and 6 boundaries** over the same three simulated seconds. Critic-world projections agree at seven exact-time/revision points. There are zero learning-decision records in this utility-policy prefix, so that table's equality is not independent evidence of learned rollout equivalence. The final GPU and Task 3 acceptance suites provide additional neural-path coverage.

Instrumented wall time for that one prefix changed from approximately 7.18 to 3.95 seconds; synchronization's cumulative time changed from approximately 2.43 to 0.0091 seconds. These are single prefix measurements under different concurrent host loads. They support the identified serialization cause and do **not** establish a full-world speedup or the moderate study's resource feasibility. Raw [before](../../artifacts/task3/gpu-performance-prefix-v1/report.json) and [candidate](../../artifacts/task3/gpu-performance-prefix-v2/report.json) profiles remain available.

## CPU regression status

The completed [CPU regression v1](../../artifacts/task3/gpu-cpu-regression-v1/qualification.json), before the collector read-view optimization, passes all 18 commands with no source drift on build `3f7cac66042faca234bbd8c96871d7fb7e3aad8430d97512f9e469453f4b62a0`. It includes 278 Task 3 cases, 543 unique selected legacy cases, 146 architecture checks, 14 Task 3 harness tests, 58 legacy harness tests, 8 formal harness tests, and passing default/custom differential comparisons.

The [final-build CPU regression v2](../../artifacts/task3/gpu-cpu-regression-v2/qualification.json) completed at 22:55 UTC with **all 18 commands passing and no changed source pins**. It includes Task 3 audit/harness/acceptance/evidence; legacy audit/harness; architecture; formal harness; core, statistical, training, browser, performance, rendering and model-behavior cases; and default/custom differential comparisons. Its [Task 3 report](../../artifacts/task3/gpu-cpu-regression-v2/acceptance/report.json) records 278/278 passes. The complete qualification report has SHA256 `7b34b7e57da249377d47cee21483ff51387b6e341bf10137658a570e3f97cef4`.

The [provenance review](../../artifacts/task3/gpu-regression-provenance/review.json) covers the user's changed Task 3 plan. It preserves prior trusted plan hashes and the ontology-manifest chain; the differential verifier's AST differs only in its exact `TRUSTED_PLANS` tuple. Its associated [verification](../../artifacts/task3/gpu-regression-provenance/verification.json) passes the audit, harness, and both differential corpora. No semantic assertion was weakened to accommodate the plan update.

The selected CPU scope omits the separately budgeted Task 3 scaling and optional mid-world training-resume profiles, and the legacy `BASELINE_full_default_model_run`. These omissions are not skips counted as passes. The historical 1,000-agent baseline is not a new GPU qualification.

## Ontology, artifact, and checkpoint compatibility

No ontology modification was required. Action legality, biological transitions, role effects, observation boundaries, within-world event order, physical time, and rewards remain under the existing simulator. Centralized critic inputs remain confined to learning.

The actor architecture, encoders, candidates, and portable actor format remain unchanged. Existing actors can retain compatibility subject to their ordinary source/ontology/tensor pins. Device choice remains an explicit runtime setting. Training checkpoints pin executable sources and environment details, now including CUDA execution provenance. The new GPU study starts fresh; an older CPU training checkpoint is not silently migrated or advertised as an exact CUDA resume. Exact continuation is qualified at completed optimizer-update boundaries in the same execution profile. Mid-world optimizer continuation is not implemented.

## Moderate study and competence status

The [candidate 03 collection record](../../artifacts/task3/gpu-study-v1/candidate-03/profile/collection.json) contains the completed open and scarce worlds, each with 32 initial agents and 600 simulated seconds. The [open episode](../../artifacts/task3/gpu-study-v1/candidate-03/profile/workers-2/episode-00-open/episode.json) records 14,422 decisions (9,563 Human and 4,859 Zombie); the [scarce episode](../../artifacts/task3/gpu-study-v1/candidate-03/profile/workers-2/episode-01-scarce/episode.json) records 14,608 (9,735 Human and 4,873 Zombie). All of these decisions are learning decisions in this two-species collection. Before optimization, the driver passed exact serial/parallel comparison of its declared `OUTCOME_KEYS`: scores, actions, outcomes, role decisions, final counts, total decisions, and learning decisions. This is equality of those metric fields, not complete-history byte parity. The final [profile report](../../artifacts/task3/gpu-study-v1/candidate-03/profile/report.json) and closed phase ledger are **PASS**; the intermediate collection record retains its earlier `RUNNING` label.

PIDs 801828 and 801825 have overlapping measured execution intervals. Both episode receipts observe the Human actor, Human critic, Zombie actor, and Zombie critic—and their inputs/outputs—on `cuda:0`. They retain the path and hash of each role's execution trace: 661 CUDA kernel events in the open-world traces and 664 in the scarce-world traces, 1,325 in total. The maximum recorded per-worker CUDA allocation during collection is 64,418,816 bytes. Collection observations are separate from the optimizer evidence below.

The measured parallel outer collection time is **1,968.442593 seconds**. The reused serial runs' completed collector durations sum to **3,784.505906 seconds**. Their approximately 1.92 ratio compares different timing boundaries: parallel time includes worker/network startup, checkpoints, final commit hashing, and pool exit; the noncontiguous serial sum excludes startup and final hashing. It excludes paused time and failed prefixes, whose actual active costs remain carried in the ledger. This is a conservative collection-cost comparison, not a matched end-to-end speedup measurement or proof that the full study fits its budget.

The [500-row early alias diagnostic](../../artifacts/task3/gpu-study-v1/parallel-early-prefix-500-alias-proof-v1.json) covers the first 500 committed policy decisions **per world** only. Its original raw comparison failures remain preserved. The differing decoded values were exclusively configured model aliases derived from different artifact locations; the corresponding manifests, weight bytes, and tensor checksums were verified equal. Substituting only those proven aliases yielded exact equality of every other decoded field and nondata column, including actions. This supports early behavior parity under verified location aliases; it establishes neither full-world nor raw-byte parity.

The fixed [Human PPO profile audit](../../artifacts/task3/gpu-study-v1/human-ppo-profile-review-v1.json) passed **18/18 checks** and embeds the completed Human receipt. Human optimization took **3,694.272997 seconds** over 19,298 distinct learning decisions, with all four epochs completed and no early stop. The actor performed 296 optimizer steps and 77,192 decision presentations across epochs; the critic performed 40 steps with 9,608 team-value targets and 77,192 individual-value targets. These epoch-repeated counts are not additional collected experience. This fixed audit preserves the Human evidence; the final progress and combined-profile reports now contain both species.

The Human receipt records actor/critic parameters, inputs, outputs, and gradients on `cuda:0`, finite stored diagnostics, and 118,116,864 bytes peak CUDA allocation. Its four forward/optimizer trace windows were independently hash-checked and contain 679 kernel events; the count covers those captured windows only. Actor and critic parameter changes were checked by the frozen driver's before/after in-process tensor digests. The profile does not save updated actor/critic model files or raw gradients, so this audit is not an independent checkpoint tensor-difference or raw-gradient audit. This is a completed Human measurement update using initial profiling policies, not one of the main eight training updates or a trained Human/Zombie deliverable.

The [Zombie and combined-profile audit](../../artifacts/task3/gpu-study-v1/completed-profile-zombie-review-v1.json) passed **16/16 checks**. Zombie optimization completed four epochs without early stopping in **1,841.155775 seconds**, using 9,732 distinct learning decisions. Its 150 actor steps used 38,928 epoch-repeated presentations; 40 critic steps used 9,608 team and 38,928 individual targets. Actor/critic parameters, inputs, outputs, and gradients were recorded on `cuda:0`, numerical diagnostics were finite, and both in-process parameter-change flags were true. Four independently hash-checked trace windows contain 679 CUDA kernel events, with 132,447,232 bytes recorded peak CUDA allocation. The same saved-tensor and trace-window limitations apply as for Human profiling. Combined optimization took **5,535.428772 seconds**; the main eight-update study remains unstarted.

The [completed resource observation](../../artifacts/task3/gpu-study-v1/resource-observation-03/summary.json) contains 760 samples and no GPU-query errors. Sampled peaks were 6,974,992,384 bytes aggregate tracked-process RSS and 725,614,592 bytes tracked GPU memory. Total device usage peaked at 3,294,625,792 bytes, including any unrelated graphics or compute use. Sampling can miss instantaneous peaks; these values are distinct from PyTorch's per-process allocation counters.

The [reuse evidence diagnosis](../../artifacts/task3/gpu-study-v1/reuse-shm-diagnosis-v1/report.json) audited all 134 reused file pins after evaluation-cost preflight failed: 132 match exactly; two `rollout.sqlite-shm` files differ only in modification time. Their hashes and lengths, all persistent database/WAL/source/receipt pins, and all nine inventories still match. Completed-world WALs are empty or absent; the interrupted prefix's nonempty WALs remain unchanged. Attempt 1 remains FAIL and charged; it created no evaluation-cost worlds. The audit does not identify which historical process touched the timestamps.

The immutable [timestamp-only amendment](../../artifacts/task3/gpu-study-v1/reuse-shm-mtime-amendment-v1.json), SHA256 `28aaa2a38338afe2e6f0b8f6306a6f9ca1d481f61737250b0379e3f32e4fe553`, authorizes only two exact in-memory modification-time substitutions. The [wrapper](../../artifacts/task3/gpu-study-v1/continue_study_shm_mtime_v1.py), SHA256 `5e0e275885e009142edfbd87888eab78e4d2ed8974b4f1ff347e9c1f44788385`, imports the unchanged driver and overrides only reuse verification, delegating its original content, inventory, and resource checks before restoring the original in-memory receipt. Audited inode/ctime identities are also checked. There is no database/WAL/content exception and no change to production source, the original reuse receipt, or prior failed phases.

Independent checks passed **63/63**: [31 wrapper checks](../../artifacts/task3/gpu-study-v1/shm-mtime-wrapper-review-v1/report.json), including actual verification of 134 pins and nine inventories; [11 supplementary checks](../../artifacts/task3/gpu-study-v1/shm-mtime-wrapper-supplement-v1/report.json); [8 mocked coordinator flows](../../artifacts/task3/gpu-study-v1/continuation-runner-review-v1/report.json); and [13 static checks](../../artifacts/task3/gpu-study-v1/continuation-delegation-static-review-v1.json). They verify the narrow continuation contract, not learned competence.

The [continuation coordinator](../../artifacts/task3/gpu-study-v1/run_pipeline_continuation_v1.py), SHA256 `414f1e6b8c418ab31ef765ef348d1eaee39981e9856c663256234ccb3e47075e`, ran under [execution-freeze-continuation-v1.json](../../artifacts/task3/gpu-study-v1/execution-freeze-continuation-v1.json), SHA256 `09580f6d5d40ea8fcf19bd4cb081f52515cfca17e84e260b7f4ef55569789afc`. Its historical executed command from the repository root is recorded below. The coordinator has exited; this frozen command does not authorize another retry:

```bash
PYTHONPATH=src:. PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
CUBLAS_WORKSPACE_CONFIG=:4096:8 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
.venv-training-gpu/bin/python -u \
artifacts/task3/gpu-study-v1/run_pipeline_continuation_v1.py \
--freeze artifacts/task3/gpu-study-v1/execution-freeze-continuation-v1.json \
--freeze-sha256 09580f6d5d40ea8fcf19bd4cb081f52515cfca17e84e260b7f4ef55569789afc \
> artifacts/task3/gpu-study-v1/pipeline-continuation-v1.log 2>&1
```

The [closed coordinator receipt](../../artifacts/task3/gpu-study-v1/candidate-03/pipeline-continuation-01/status.json) is **FAIL, stopped after `admit`**. Former PID 817403 exited with code 1 after evaluation-cost attempt 2 passed. This one reviewed retry required the exact original failed preflight and an absent evaluation-cost directory at entry. Completed collection and optimization were retained without repetition; both earlier failed receipts remain historical evidence. All 12 closed starting ledger rows and carried/diagnostic costs were preserved, and new phase/coordinator time was charged. The original eight-hour, 150-GiB retained-data, and 100-GiB free-reserve limits were never enlarged. Direct original driver commands remain explanatory phase bodies and cannot bypass the refused admission.

The [final cost report](../../artifacts/task3/gpu-study-v1/candidate-03/evaluation-cost/report.json), SHA256 `cac5da996ffa6bec7f7da371ee7f59e1c82958bb6f50b9dfa27054b2f8d0e6ce`, is **PASS**. All four conditions used the same two training-origin open/scarce cases, labeled `development`, with two overlapping workers, 32 initial agents, and 600 simulated seconds per world:

| Condition and report | Pair outer seconds | Retained study growth, GiB | Actual CUDA neural roles | Kernel events in retained trace windows |
| --- | ---: | ---: | --- | ---: |
| [Utility reference](../../artifacts/task3/gpu-study-v1/candidate-03/evaluation-cost/utility-reference/report.json) | 235.040423 | 1.189 | None | 0 |
| [Human versus utility](../../artifacts/task3/gpu-study-v1/candidate-03/evaluation-cost/human-vs-utility/report.json) | 1,091.432492 | 3.879 | `opponent/Human` | 496 |
| [Zombie versus utility](../../artifacts/task3/gpu-study-v1/candidate-03/evaluation-cost/zombie-vs-utility/report.json) | 282.155586 | 1.322 | `opponent/Zombie` | 490 |
| [Learned pair](../../artifacts/task3/gpu-study-v1/candidate-03/evaluation-cost/learned-pair/report.json) | 1,878.754894 | 4.794 | `opponent/Human`, `opponent/Zombie` | 986 |

All neural roles were observed on `cuda:0`; utility used CPU rules with no neural roles or kernels. No critics or optimization ran in these inference-only worlds. The [independent cost audit](../../artifacts/task3/gpu-study-v1/evaluation-cost-receipt-audit-v1/report.json), SHA256 `0a54b5f09da690d4d9e48bcc683da509c4eedf11fcc7388b137e8594d68d5c1d`, passed the case/policy identity, complete horizon, species-count, role/device, trace-hash, and worker-overlap checks. These are **initial frozen profiling weights**, including the condition named “learned pair”; they are neither the PPO-updated profiling tensors nor trained deliverables. Trace counts are bounded-window observations, and the audit does not claim held-out or trained-policy quality.

The [admission receipt](../../artifacts/task3/gpu-study-v1/candidate-03/admission.json), SHA256 `689a9cc38367328599f7041b55e25454375222b00bb246b4802db77d0d43e538`, records **REFUSED** on all three resource checks. The fixed [closed summary](../../artifacts/task3/gpu-study-v1/admission-summary-closed-v1.json), SHA256 `668b2f760a6c9f7dbde5beabb072ab75155d8834068471903ec18ecab4b89ffd`, and [independent arithmetic audit](../../artifacts/task3/gpu-study-v1/independent-completed-admission-audit-v1.json) report:

| Component | Active hours | Retained GiB |
| --- | ---: | ---: |
| Closed usage, including carried work and coordinator overhead | 4.77 | 40.89 |
| Projected remaining full study | 58.29 | 615.52 |
| Required total | 63.06 | 656.41 |
| Original approved limit | 8.00 | 150.00 |

The closed snapshot has **340.50 GiB free**, leaving a projected **375.03 GiB free-capacity shortfall** after preserving the 100-GiB reserve. The unchanged-scope rounded proposal is **64 total active hours, 657 GiB retained data, and 376 GiB additional free capacity**. It is not an approved increase. The estimate includes a 1.5 factor, eight checkpoints' reserve (480 seconds and 2 GiB), four updates per species, and all 128 final validation/test worlds. The limiting observed focal counts are 6,750 Human and 1,313 Zombie decisions per world, projecting two Human worlds and eight Zombie worlds per update: 40 training worlds in total. No compression credit is applied. Two initial-policy layouts and one optimizer profile per species cannot guarantee future-policy runtime or final audit/demo costs; these remain planning projections rather than completion guarantees. Final independent tensor/checkpoint audits, installation, and runtime/GUI demonstrations are not separately measured projection line items.

The [continuation observer](../../artifacts/task3/gpu-study-v1/resource-observation-04/summary.json) is **COMPLETED** with 351 samples and zero GPU-query errors. Sampled peaks were 6,882,267,136 bytes aggregate tracked-process RSS and 931,135,488 bytes tracked GPU memory; total device usage, including unrelated work, peaked at 3,481,272,320 bytes. Sampling can miss instantaneous peaks and differs from PyTorch allocation counters. The [post-run source-integrity receipt](../../artifacts/task3/gpu-study-v1/resumed-study-source-integrity-v1.json) passed with the user's master plan unchanged.

The [recovery prefix comparison](../../artifacts/task3/gpu-study-v1/candidate-02/recovery-prefix-comparison-v1.json) matches all 11,018 previously committed policy-decision rows, across every column, through simulated time 452.5. The original interrupted database and WAL bytes remain preserved. This is deterministic prefix evidence, not mid-world optimizer continuation.

The [copy-only compression diagnostic](../../artifacts/task3/gpu-study-v1/candidate-02/diagnostics/archive-feasibility-02/report.json) passed on the completed open-world SQLite files: 5,745,090,560 original bytes produced 1,444,758,553 gzip-1 bytes, with exact decompressed checksums and unchanged originals. The diagnostic took 50.50 seconds. It sampled one episode, retained all original files, and reclaimed no space. Current admission still projects raw retained data; compressed storage requires its own restoration/access workflow and cannot be assumed from this measurement alone.

**Not completed:** the main eight-update training run; final trained Human/Zombie artifact identities and update counts; validation and sealed-test reports for the declared opponent conditions; installation and runtime/GUI demonstrations; and resource measurements for those unexecuted stages. Further work requires a separately approved resource or scope revision and reviewed execution procedure. Neither the full rounded proposal nor a smaller pilot has been authorized by the completed measurements.

The [study work record](../../artifacts/task3/gpu-study-v1/work-status.json) records the stopped state and remaining work. Add main-study receipts only after those outputs exist and have been verified. The GPU qualification and initial profiling actors are fixtures, not the requested non-trivial trained deliverables.

Even a fully completed pipeline study does not establish convergence, robust superiority to utility, or cooperation. One initialization seed and the proposed modest scenario replication support descriptive outcomes and pipeline qualification. Capability claims require independently trained replicates, prespecified comparisons, appropriate uncertainty estimates, and the separate survival-improvement gate.
