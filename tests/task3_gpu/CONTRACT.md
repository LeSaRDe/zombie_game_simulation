# GPU execution supplement

This supplement is independently authored from the approved
`prompts/task_3_gpu_parallel_execution_plan.md`. It does not replace or weaken
the original Task 3 assertions. Its semantic sources are frozen before the
GPU implementation begins. Production developers receive this interface
contract but do not inspect the tests until their implementation freeze.

The existing `train` and `evaluate` public APIs accept settings containing
`device` and `env_workers`. Evaluation's CLI exposes `--device` and
`--env-workers`. A CUDA request must not silently execute learned models on CPU.

Each completed episode's `metrics.execution` contains `pid`, `started_unix`,
`finished_unix`, `requested_device`, `actual_devices` (a mapping from semantic
role/species to observed tensor device), `cuda_kernel_events`, `trace_path`, and
`peak_cuda_bytes`. A CUDA neural episode contains a nonzero CUDA kernel count,
an existing profiler trace, and nonzero peak CUDA allocation. CUDA training
update diagnostics contain `execution` with the same fields plus `gradients`
(a role/species to observed gradient-device mapping). These receipts supplement
independent forward hooks and numerical comparisons; configuration values alone
are not acceptable placement evidence.

`execution.prepare_network(module, device)` returns the prepared module.
Its CUDA deterministic pooling adaptation must preserve the centralized
critic's fixed-grid forward values, input/parameter gradients within declared
CPU/CUDA tolerances, and state-dictionary parameter keys.

The strict condition-selection API is
`freeze_selection(..., policies=None, opponent=None)`. Explicit `policies`,
including `{}` for utility-only evaluation, selects the new strict contract:
bind both effective policy manifests, device/worker/thread settings, condition
label, validation evidence, and the split's case identities. Omitted `policies`
preserves the prior API. Strict held-out evaluation rejects any changed selected
artifact, opponent policy, condition label, or execution profile. It accepts
unchanged per-condition evaluation. All input cases, including worker failures,
remain represented in stable input order in the final report.

Run `python -m tests.task3_gpu.run --output <fresh-directory> --profile gpu`
under a CUDA-capable interpreter with host device access. GPU unavailability is
a failure, never a passing skip. `--profile cpu` runs only explicitly listed
CPU-compatible supplemental cases and cannot qualify CUDA. `--case` may select
individual full test IDs; the report records its actual selected scope.

Small synthetic scenarios are correctness fixtures. They do not replace the
moderate study, exposure gate, resource admission, or full evaluation specified
in the execution plan. CPU/CUDA numerical checks have tolerances; same-device
completed-update resume and equal-workload parallel comparisons are stronger
determinism checks. Actor/runtime arrays, immutable artifacts, histories, and
failures are retained under the requested output root.
