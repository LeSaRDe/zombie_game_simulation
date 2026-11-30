# Task 3 GPU study: stopped at measured resource admission

Updated November 30, 2026. **Awaiting the user's resource/scope decision; no study jobs are running.** This supersedes the older pause handoff as the current operational state, while preserving that historical record.

## User intent and approval boundary

The current master-plan step remains GPU/parallel training of the first non-trivial Human/Zombie pair plus a comprehensive training/testing/evaluation/save/load/framework guide. The user approved the isolated CUDA installation and scoped implementation, paused, then explicitly requested resumption. The approved limits remain eight active experiment hours, 150 GiB retained study data, and at least 100 GiB physical free disk. Resumption did not expand those limits.

All work possible through measurement/admission has finished. The [resource revision proposal](task_3_gpu_resource_revision.md) offers two concrete, **not-yet-approved** options: preserve the original scope with 64 total active hours/657 GiB and at least 376 GiB additional free disk, or a smaller local pilot with 22 total hours/213 GiB. Both totals include consumed resources. Do not launch either until the user chooses and authorizes it. Once authorized, do not ask for the same approval again.

## Completed and pending

- Isolated `.venv-training-gpu`: Python 3.12.3, PyTorch 2.5.1+cu124, CUDA 12.4, cuDNN 9.1; RTX A5500 Laptop, driver 580.178.04. CPU environment and system driver preserved.
- Final production build `f54706152118d9321ceb8495923bb2031c2d1097a5da3762ce25ece527a2fa4f`: 11/11 GPU supplement cases, zero skips; all 18 CPU qualification commands passed. Final source-integrity check passed for all 137 frozen files. User master-plan hash remains `73535ac0ff1ee825e9d5f1130583cba09417985f0cdd79d71b32df8626ece668`.
- Four utility probes passed all non-trivial exposure gates. Matched complete open/scarce CUDA collection passed: two overlapping workers, each world 32 initial agents/full 600 seconds, seven declared outcome fields equal to serial. Parallel outer time 1,968.442593 seconds; the 1.9226 serial/parallel cost ratio has different timing inclusion and is not a matched end-to-end speedup claim.
- Both four-epoch PPO profiles passed with recorded CUDA actor/critic changes: Human 3,694.272997 seconds/19,298 distinct decisions; Zombie 1,841.155775 seconds/9,732. Independent receipt/trace audits passed. Updated profiling tensors were not saved as final trained actors.
- All four inference-cost conditions passed on two training-origin worlds each. Neural policies are initial frozen exports. Utility/Human-only/Zombie-only/pair outer times were 235.040423/1,091.432492/282.155586/1,878.754894 seconds. Actual neural roles, CUDA traces, policy identities, full horizons, and worker overlap passed independent checks.
- Main eight-update training, trained actor exports, final validation, sealed tests, exact final-checkpoint audit, and final-actor runtime/GUI demonstrations remain **unstarted**. No capability or convergence claim is supported.

## Exact stopped state

Root: `/home/fmeng/workspace/zombie_game_simulation/artifacts/task3/gpu-study-v1`.

Current study: `candidate-03`. Its `admission.json` is `REFUSED` for all three limits; SHA256 `689a9cc38367328599f7041b55e25454375222b00bb246b4802db77d0d43e538`. Remaining full-scope projection: 209,844.98107676778 seconds and 660,914,606,984 bytes. Current closed usage: 17,184.152149270987 seconds and approximately 43,905,360,250 bytes, including carried candidates. The final ledger SHA256 is `b93426e8594b8924504648fa3b15b26b148232027866ad0a4f4b2d7c9f7324c2`.

The explicit continuation's `candidate-03/pipeline-continuation-01/status.json` is `FAIL` after `admit`, as expected for refusal. It ran only `evaluation-cost` attempt 2 (`PASS`) then `admit` attempt 1 (`FAIL`). Earlier failures remain unchanged. Do not rerun this immutable coordinator or overwrite admission.

Execution session 3541 exited 1; coordinator PID 817403 is gone. Resource-observer session 32656 exited 0; observer PID 817507 is gone. `resource-observation-04/summary.json` is `COMPLETED`: 351 samples, no GPU-query errors, 6,882,267,136 bytes peak sampled aggregate RSS, 931,135,488 bytes tracked GPU memory. Device-wide memory/utilization include other applications and are not study-only. `continuation-process-exit-verification-v1.json` independently confirmed that all 12 observed process identities had exited, distinguishing PID reuse by start ticks. Independent receipt/arithmetic monitors also finished.

## Frozen continuation evidence

The original qualified driver and production sources are unchanged. The separate continuation only substituted two independently audited SQLite SHM modification timestamps in memory, preserving identical bytes/hashes, all persistent data/WAL pins, inventories, and failures. All 63 independent continuation checks passed.

| Artifact under the evidence root unless indicated | SHA256 |
| --- | --- |
| `scripts/task3_gpu_study.py` at repository root | `68640ae7f412b2397ac74f603d5e6e1413101fe7d2510914416fdbc2169cc0b5` |
| `continue_study_shm_mtime_v1.py` | `5e0e275885e009142edfbd87888eab78e4d2ed8974b4f1ff347e9c1f44788385` |
| `run_pipeline_continuation_v1.py` | `414f1e6b8c418ab31ef765ef348d1eaee39981e9856c663256234ccb3e47075e` |
| `execution-freeze-continuation-v1.json` | `09580f6d5d40ea8fcf19bd4cb081f52515cfca17e84e260b7f4ef55569789afc` |
| `reuse-shm-mtime-amendment-v1.json` | `28aaa2a38338afe2e6f0b8f6306a6f9ca1d481f61737250b0379e3f32e4fe553` |
| `candidate-03/evaluation-cost/report.json` | `cac5da996ffa6bec7f7da371ee7f59e1c82958bb6f50b9dfa27054b2f8d0e6ce` |
| `evaluation-cost-receipt-audit-v1/report.json` | `0a54b5f09da690d4d9e48bcc683da509c4eedf11fcc7388b137e8594d68d5c1d` |
| `evaluation-cost-receipt-audit-v1/completion.json` | `d9362ecd58f590f0cae8a41b2e215c2a04b0d865121a525916868cc137320f26` |
| `admission-summary-closed-v1.json` | `668b2f760a6c9f7dbde5beabb072ab75155d8834068471903ec18ecab4b89ffd` |
| `independent-completed-admission-audit-v1.json` | `1457198c2149cb2a9bced23fbabd7901671eb64d54297452c5d603c34d2ae8f3` |

Use the full receipts, [guide](../docs/marl/GPU_TRAINING_GUIDE.md), [qualification](../docs/marl/GPU_QUALIFICATION.md), and `work-status.json` for remaining details. The original partial scarce world, recovery verifier failure, corrected verification-only receipt, and first evaluation-cost preflight failure remain retained. Never restore SHM timestamps or erase failed attempts. Read completed SQLite databases immutably only after proving WAL is empty; never ignore a nonempty WAL.

## Resume after the user's decision

1. Read the latest user reply, the resource revision proposal, and the approved original plan. Verify the selected limits and scope, source/environment pins, closed ledger, and actual disk availability.
2. Keep the existing candidates and their receipts immutable. Create the separately reviewed candidate/driver required by the selected option, carrying all prior costs and reusing completed measurements. No automatic retry of the refused candidate is supported.
3. Re-run measured admission under the explicitly approved limits before main training. Preserve two-worker CUDA execution, source/condition provenance, failure accounting, and the physical free-disk guard.
4. Complete the selected main training/validation/freeze/test sequence, then audit saved actors/checkpoints and demonstrate framework installation/use. The existing `audit_final.py` and `framework-demo/review-candidate03-v1.json` were prepared for eight updates and candidate 03; they were **not executed**, and must be rebound/reviewed for the newly declared candidate and counts. Do not blindly invoke their old paths.
5. Update the guide and qualification with actual final actor IDs and outcomes. No commit, external message, cloud deployment, or data deletion has been requested.
