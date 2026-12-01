# GPU and parallel training: Human and Zombie models

**Completed: approved smaller local pilot.** Four alternating updates (two per species), all 32 final evaluation worlds, installation, saved-tensor and CUDA checkpoint checks, runtime verification, and the GUI demonstration passed. Training collected 50,993 distinct learning decisions. Total recorded usage is approximately **12.93 active experiment hours and 108.77 GiB**, including earlier work and failed attempts, within the approved 22 hours/213 GiB. About 271.68 GiB remained free at completion, above the 100-GiB reserve. The pilot ran November 30–December 1, 2026. The initial runtime verifier failure is preserved with its separate passing verification receipt, as explained in section 7.

The [selected resource plan](../../prompts/task_3_gpu_resource_revision.md), [authorization](../../artifacts/task3/gpu-study-v1/pilot-authorization-v2.json), and [current handoff](../../prompts/task_3_gpu_study_handoff.md) define this continuation. The [historical study record](GPU_STUDY_MEASUREMENTS.md) preserves the completed measurements, refused eight-update allocation, earlier failures, and original commands. This guide describes the current four-update procedure; section 12 gives a separate route for future independent studies.

The purpose is a demonstrated GPU training, testing, evaluation, and deployment pipeline. Four updates and one initialization seed do not establish convergence or reliable superiority over utility rules. The [model guide](../MARL.md) explains the architecture and stronger capability-study requirements.

One recurrent actor is shared by Human agents and another by Zombie agents. Every agent keeps private recurrent memory. The objective combines cohort survival with 25% individual-survival weight, with `alpha=.25` and `eta=.5`. Human conversion ends the Human individual-return trajectory and starts a fresh Zombie controller.

Neural forwards and gradient updates execute on the GPU. Separate CPU processes simulate independent worlds, using CUDA for learned decisions. Scheduling, geometry, legal actions, utility rules, and history persistence remain CPU work. Two world workers share one GPU. The learner waits for complete collection waves, then updates; weights stay fixed within each world.

```mermaid
flowchart LR
  W1[CPU world worker 1] <-->|neural tensors| G[CUDA frozen actors and critics]
  W2[CPU world worker 2] <-->|neural tensors| G
  W1 --> R[Complete histories and rollout shards]
  W2 --> R
  R --> L[CUDA learner after collection]
  L --> C[Completed-update checkpoint and actors]
  C -. next frozen weights .-> G
```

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
MARL_STUDY="$PWD/artifacts/task3/gpu-study-v1/candidate-04"
MARL_PRIOR="$PWD/artifacts/task3/gpu-study-v1/candidate-03"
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


## 3. Understand the frozen pilot inputs

Candidate 04 reuses qualified measurements from candidate 03; it does not repeat profiling or cost collection. The production build and original driver remain unchanged. A separate [pilot driver](../../artifacts/task3/gpu-study-v1/pilot_study_v1.py) adapts only preparation, counts, and admission, and delegates training/evaluation to the qualified implementation.

| Item | Pilot declaration |
| --- | --- |
| Worlds | Stage 2, 32 initial agents: 21 Humans, 11 Zombies; all eight specialist roles |
| Duration | 600 simulated seconds; incubation 300 seconds |
| Families | `open`, `scarce`, `infection`, `barriers` |
| Training pool | All 32 original training cases; unchanged random sampler |
| Validation and test | Four cases in each partition: the first original case within each family |
| Final conditions | Utility reference, Human versus utility, Zombie versus utility, learned pair |
| Main training | Human, Zombie, Human, Zombie; target 4,096 focal decisions per update |
| Minimum completed allocation | 16,384 learning-faction decisions; whole-world overshoot can be larger |
| Execution | `cuda:0`, two world workers, one CPU/tensor thread per process |
| Algorithm | MAPPO with GAE; hidden size 128; candidate cap 128; learning rate `3e-4`; PPO clip `.2` |
| Optimization | Up to four epochs; sequence length 32; burn-in 16; minibatch 256; buffer 8,192 |
| Initialization and selection | Seed `20261129`; final fourth completed update, declared before outcomes |

Subset selection uses only frozen order, family, seed, and identity metadata. It transfers the selected records unchanged. It does not simulate or select on held-out outcomes. The unchanged strict test loader still requires a valid condition-specific selection receipt. The [subset declaration](../../artifacts/task3/gpu-study-v1/candidate-04/splits/declaration.json) records exact IDs, seeds, source indices, and hashes. The [prepared-input receipt](../../artifacts/task3/gpu-study-v1/candidate-04/prepared-inputs.json), SHA256 `925bb38c17f3e35350ce66956cfb35e141b11a8bc29a85aa4096c06d8604eb85`, binds the subset before admission or training.

| Family | Original partition index | Validation seed | Sealed test seed |
| --- | --- | --- | --- |
| `open` | 0 | 2000000 | 3000000 |
| `scarce` | 4 | 2010000 | 3010000 |
| `infection` | 8 | 2020000 | 3020000 |
| `barriers` | 12 | 2030000 | 3030000 |

Four updates need not sample every training family. Actual sampled-family coverage must be reported. The fixed evaluation subset covers each family once per condition, giving 16 validation and 16 sealed test worlds.

## 4. Admit and launch the complete pipeline once

The [pilot coordinator](../../artifacts/task3/gpu-study-v1/run_pilot_v1.py) runs this ordered sequence:

`prepare → admit → train → validate → freeze → test → install → summarize`

The execution freeze pins the exact driver, coordinator, authorization, qualified source inventory, environment qualification, historical measurements, and independent reviews. The initial launch requires a fresh candidate directory and does not retry a failed phase. A single launch performs all core phases automatically; do not execute them again manually as the coordinator runs.

All 175 independent orchestration checks passed before launch. The [execution freeze](../../artifacts/task3/gpu-study-v1/execution-freeze-pilot-v1.json) binds 137 qualified production files and 61 evidence/code pins. The actual fresh-start command was:

```bash
"$MARL_PY" -u artifacts/task3/gpu-study-v1/run_pilot_v1.py \
  --freeze artifacts/task3/gpu-study-v1/execution-freeze-pilot-v1.json \
  --freeze-sha256 "994a7c391a73ea9b2144b82d99cb1b912a608b710ab22a810badd25a858f4a23"
```

This command has already launched. It is a fresh-start command, not a resume command, and refuses the now-existing candidate 04. The retained output is `artifacts/task3/gpu-study-v1/pipeline-pilot-v1.log`. The main coordinator and resource observer have exited successfully; their historical identities and final receipts are retained in the handoff.

Admission carries all earlier active time, failed attempts, and retained candidate data exactly once. Historical measurements project approximately 16.98 additional active hours and 171.22 GiB, for approximately 21.75 total hours and 212.11 GiB before new preparation/coordination costs. The calculation includes a 1.5 safety factor and four checkpoint reserves. It assumes no compression savings. Final-policy costs and final demonstrations can differ from the initial-policy measurements; actual guards remain active throughout.

The actual [admission receipt](../../artifacts/task3/gpu-study-v1/candidate-04/admission.json) is **ADMITTED**. Including preparation and costs at admission, it projects **21.7581 total hours and 212.1091 GiB**, leaving **168.37 GiB free**. The [independent preparation/admission audit](../../artifacts/task3/gpu-study-v1/pilot-preparation-admission-independent-v1.json) passed exact subset, identity, carry, and arithmetic checks. `REFUSED`, a failed phase, or a resource guard stops the pipeline. Total limits include validation, testing, audits, and demonstrations; user waiting time does not count as active experiment time.

Run long jobs in a persistent terminal, retain their logs, and keep the source, environment, recipes, and split files unchanged. Core progress is recorded in `pipeline/status.json`, per-phase logs, and `ledger.json`. The resource observer reports tracked process memory and GPU use; device-wide counters may include other applications.

## 5. Train, save checkpoints, and handle interruption

The coordinator requests exactly one additional update at a time. It sets the cumulative target to **actual decisions already collected + 4,096**, then continues from the latest completed-update checkpoint. This handles complete-world overshoot without accidentally skipping a species' next update. Budgeted decisions belong to the currently learning faction; they are not decisions per agent and do not count every opponent decision.

After each update, inspect `training/metrics.json`: the alternating species, actual focal decisions, actor and critic steps, finite losses, KL, gradient norms, and CUDA execution receipt. Both actor and critic must receive CUDA gradients. The independent final audit passed comparisons of saved tensors and optimizer states across all four checkpoints, including the unchanged opponent during each focal update.

Each immutable checkpoint holds both actors, both critics, Adam states, global and private random states, the opponent league, counters, scenario/settings identities, and executable/environment pins. `training/latest_checkpoint.json` points to the most recent completed update. The [completed training receipt](../../artifacts/task3/gpu-study-v1/candidate-04/trained.json) identifies the final [Human actor](../../artifacts/task3/gpu-study-v1/candidate-04/training/actors/update-000004/human/manifest.json), [Zombie actor](../../artifacts/task3/gpu-study-v1/candidate-04/training/actors/update-000004/zombie/manifest.json), and [fourth checkpoint](../../artifacts/task3/gpu-study-v1/candidate-04/training/checkpoints/update-000004/manifest.json).

All four main updates completed at approximately 02:29 UTC on December 1 (November 30 evening locally). Validation and sealed testing subsequently passed all 32 worlds; the final artifact, runtime and GUI checks are complete. The retained [training metrics](../../artifacts/task3/gpu-study-v1/candidate-04/training/metrics.json) record exact counts and diagnostics.

| Update | Species | Distinct learning decisions | Epochs | Actor steps | Critic steps | Captured CUDA kernels |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Human | 16,073 | 4 | 246 | 104 | 681 |
| 2 | Zombie | 9,833 | 4 | 152 | 40 | 678 |
| 3 | Human | 19,017 | 4 | 292 | 40 | 388 |
| 4 | Zombie | 6,070 | 4 | 92 | 92 | 390 |

All four updates recorded actor/critic parameters, forwards, and gradients on `cuda:0`. Kernel counts cover retained trace windows, not every kernel executed. The cumulative distinct learning count is **50,993** (Human: 35,090; Zombie: 15,903). The eight training worlds each reached 600 seconds with 32 initial agents and contain 102,033 total faction decisions. Four epochs produced 203,972 learning-decision presentations, 782 actor optimizer steps, and 276 critic steps. Repeated presentations are separate from distinct decisions. The [saved-tensor audit](../../artifacts/task3/gpu-study-v1/candidate-04/final-checks-01/tensor-audit.json) passed against the actual final files.

Actual training coverage under the fixed sampler was:

| Family | Human learning worlds | Zombie learning worlds |
| --- | --- | --- |
| Open | 1 | 1 |
| Scarce | 1 | 1 |
| Infection | 0 | 1 |
| Barriers | 2 | 1 |

Human had no infection-family draw. Human faced utility once, the latest policy once, and historical snapshots twice. Zombie faced utility once, the latest policy twice, and a historical snapshot once. A historical snapshot can contain the most recent saved policy; source labels do not establish distinct opponent strengths.

A world may run for a long time before its completed receipt appears. Growing SQLite/WAL files alone do not prove completion. `episode.json` and `rollout-commit.json` are written after a world finishes. Keep partial histories after interruption.

The pilot coordinator stops owned processes and performs no automatic retry. Resuming a failed or interrupted attempt requires inspecting its closed ledger, retaining failed work and costs, checking the remaining allocation, and using an explicitly reviewed continuation from the last completed update. Mid-world or mid-optimizer training resume is not implemented.

For a separately planned general-CLI study in section 12, the supported cumulative continuation form is:

```bash
"$MARL_PY" -m zombie_sim.cli marl train "$MARL_NEW_ROOT/recipe.json" \
  --output "$MARL_NEW_ROOT/training" \
  --resume "$MARL_NEW_ROOT/training/latest_checkpoint.json" \
  --decisions "<larger-cumulative-target>"
```

This general command does not enforce the pilot ledger and must not bypass it. Exact continuation requires the same source, scenario distribution, CUDA environment, worker count, numerical settings, and seeds. A CPU smoke checkpoint cannot be resumed as this CUDA study. Changing curriculum or device creates a different experiment.

## 6. Validate, freeze each condition, then test once

The coordinator evaluates the final fourth-update actors in four conditions:

| Condition | Human policy | Zombie policy |
| --- | --- | --- |
| `utility-reference` | Historical utility | Historical utility |
| `human-vs-utility` | Final learned Human | Historical utility |
| `zombie-vs-utility` | Historical utility | Final learned Zombie |
| `learned-pair` | Final learned Human | Final learned Zombie |

Every condition uses the same four validation cases and two world workers. Learned inference uses CUDA; utility rules remain CPU work. Evaluation collects no training gradients or critics. A report's `PASS` means its declared worlds completed, not that a learned policy beat utility.

The freeze phase creates a separate strict selection for each condition. It binds effective policies, actor hashes, utility opponent identity, validation evidence, split identity, objective, and execution settings. A selected learned pair cannot authorize a Human-versus-utility test.

All 16 validation worlds passed, and the four strict selections were frozen before testing began at approximately 04:22 UTC on December 1. All 16 sealed worlds then passed, once per condition. Results cannot trigger checkpoint replacement, seed selection, or scenario redesign within this pilot. Reports and histories live under `validation/<condition>` and `test/<condition>`; condition bindings live under `selections`. The [independent final evaluation review](../../artifacts/task3/gpu-study-v1/pilot-final-evaluation-review-v1/report.json) passed 2,447 recorded checks, including all report and trace hashes, complete horizons, worker overlap, actual CUDA actor roles, and strict selection bindings. Its 32 traces contain 7,900 recomputed CUDA kernel events.

## 7. Verify the saved artifacts and ordinary framework behavior

`CORE_PIPELINE_PASS` covers main training, validation, sealed testing, installation, and summary. Final delivery additionally requires four bounded checks using the same actors:

1. **Saved-tensor audit:** compare all four checkpoint transitions, actual training-rollout counts, immutable actor exports, real CUDA traces, and overlapping workers. Read only completed SQLite files with absent/empty WAL and journal files.
2. **Checkpoint diagnostic:** restore final actors, critics, Adam, random states, league, and counters; compare an in-memory reference with an additional official save/load round trip on one fixed saved training decision per species. Both branches take the same tiny actor/critic optimizer step and must match bitwise. This adds no main update or world and is not a full fifth recurrent PPO update. The qualified GPU suite separately tests full optimization continuation.
3. **CUDA runtime demonstration:** install final actors in a separate catalog, run ordinary framework decisions, and verify conversion and checkpoint reload preserve the intended assignment and recurrent behavior.
4. **GUI demonstration:** use a separate catalog/workspace, select the installed models through the normal configuration flow, and verify runtime behavior and durable results.

The [final-check coordinator](../../artifacts/task3/gpu-study-v1/pilot-framework-demo/run_checks.py) requires the completed core receipt and a separate freeze that binds its exact script bytes, prepared inputs, and starting ledger. It reserves bounded time/output, stops on the first failure, and charges actual work to the same pilot allocation. The saved-tensor audit and [checkpoint diagnostic](../../artifacts/task3/gpu-study-v1/candidate-04/final-checks-01/checkpoint/report.json) passed. The [runtime attempt](../../artifacts/task3/gpu-study-v1/candidate-04/final-checks-01/runtime/report.json) completed its simulation and reload but failed the helper's conversion-count assertion; the first coordinator stopped before GUI execution.

The cause is confined to verification: one logical conversion emits a generic commit and a detailed transition whose `causes` points to that commit. Counting both records as independent conversions is incorrect. The unchanged engine and ontology exporter already implement this distinction. The uninterrupted and restored worlds, events, memories, decisions and random draws match exactly; both CUDA actors and 484 kernel events are retained. A new verifier checked the causal pair, controller replacement, memory retirement, infection closure, final actor identities, exact restore equality, checkpoint integrity and actual CUDA evidence from those saved files. This corrects the interpretation without recollecting a world. The original failure and its costs remain recorded.

The [112-check independent recovery qualification](../../artifacts/task3/gpu-study-v1/pilot-runtime-recovery-review-v1/qualification.json) and root review preceded a separately frozen continuation. Its [runtime verification](../../artifacts/task3/gpu-study-v1/candidate-04/final-checks-02/runtime-verification.json) and first [GUI demonstration](../../artifacts/task3/gpu-study-v1/candidate-04/final-checks-02/gui/report.json) both passed; the [closing coordinator receipt](../../artifacts/task3/gpu-study-v1/candidate-04/final-checks-02/status.json) records cleanup and costs. Passing tensor/checkpoint checks and sealed evaluations were not repeated. The historical execution command was:

```bash
"$MARL_PY" -u artifacts/task3/gpu-study-v1/pilot-framework-demo/run_checks_continuation_v1.py \
  --postcheck-freeze artifacts/task3/gpu-study-v1/postcheck-continuation-freeze-pilot-v1.json \
  --postcheck-freeze-sha256 "4b52aed72ec18def51a448551191b05a733aa0b9c69a56bc02c4cbe49ea64b6a"
```

It is a completed one-time continuation, not a retry command. It refuses the existing output directory. The GUI used ordinary portable-actor CPU defaults; its tensor placement was not instrumented. CUDA execution was independently demonstrated in the ordinary runtime, training, checkpoint diagnostic, and learned-policy evaluations.

## 8. Interpret and report the results

Keep execution readiness separate from behavior. Execution evidence includes actual CUDA tensors/kernels, concurrent world workers, finite optimization, saved actor/critic changes, completed histories, strict sealed selection, checkpoint restoration, and runtime/GUI use.

Behavioral reports contain integrated and final species populations, original-Human survival, conversions, deaths, actions/outcomes, resource use, and role exposure. Cohort scores integrate the current-species population and add a weighted terminal fraction. Original-Human survival and current Zombie population answer different questions after conversion; report both.

For this pilot's zero-discount, zero-opponent-penalty objective, the cohort score is `integral(n_species(t), 0..T) / (N0*T) + 0.5*n_species(T)/N0`, with fixed initial total population `N0=32` and `T=600`. The aggregate field `initial_survival_fraction` is the average lifetime of that species' initial controllers divided by 600 seconds. Keep endpoint alive counts as a separate measure. Condition summaries weight the four families equally.

Compare Human-versus-utility with the utility reference to describe the Human model under a fixed opponent, and Zombie-versus-utility with the reference for the Zombie model. The learned-pair condition measures their combined behavior, with both policies changed. Preserve every family result alongside these averages.

The pilot uses one initialization seed and only one test layout per family. Comparisons are descriptive. It does not establish convergence, population-level superiority, or beneficial cooperation. A stronger study needs independent training-seed replication, larger held-out sets, paired uncertainty intervals, a meaningful cohort effect, and an individual-survival guard. Keep test outcomes out of subsequent training and selection.

The [final core summary](../../artifacts/task3/gpu-study-v1/candidate-04/summary.json) records these actual results. Each row averages four complete worlds, with one per family. The lifetime columns report the normalized average initial-controller lifetime defined above.

| Partition | Condition | Human cohort | Human lifetime | Zombie cohort | Zombie lifetime |
| --- | --- | ---: | ---: | ---: | ---: |
| Validation | Utility reference | 0.924910 | 0.962957 | 0.126683 | 0.312216 |
| Validation | Human vs utility | 0.477260 | 0.709396 | 0.778529 | 1.000000 |
| Validation | Zombie vs utility | 0.977448 | 0.995397 | 0.126868 | 0.337556 |
| Validation | Learned pair | 0.965332 | 0.988839 | 0.534668 | 1.000000 |
| Sealed test | Utility reference | 0.908016 | 0.949119 | 0.209137 | 0.461259 |
| Sealed test | Human vs utility | 0.569152 | 0.748232 | 0.660127 | 0.994963 |
| Sealed test | Zombie vs utility | 0.984375 | 1.000000 | 0.146724 | 0.404106 |
| Sealed test | Learned pair | 0.952760 | 0.981587 | 0.547240 | 1.000000 |

**These first policies do not demonstrate improvement over utility.** On sealed cases with the opposing faction held at utility, the learned Human's cohort score falls from 0.908016 to 0.569152 and its normalized lifetime from 0.949119 to 0.748232. The learned Zombie's cohort score falls from 0.209137 to 0.146724 and its normalized lifetime from 0.461259 to 0.404106. The learned-pair condition has higher scores for both species than the all-utility condition, but changes both policies; it cannot establish better performance against a fixed opponent or cooperation. These outcomes support completing the pipeline pilot and retaining utility as the behavioral reference. No outcome-driven retraining or test repetition was performed.

Actual training counts, coverage, and actor paths are recorded in section 5. The [independent results/device review](../../artifacts/task3/gpu-study-v1/pilot-guide-results-device-review-v1.json) checked every table value and recomputed all 16 species aggregates from the 32 completed world reports. Historical cost-world outcomes used initial frozen measurement actors and are separate from the final trained-policy results above.

Final recorded active time is **46,533.770867 seconds (12.9260 hours)**, including 4.7734 hours of carried work and all failed experiment attempts. Retained study data is approximately **108.77 GiB**, with about **271.68 GiB free** at completion. The [closed ledger](../../artifacts/task3/gpu-study-v1/candidate-04/ledger.json) and closing coordinator receipt are authoritative for phase accounting; time spent awaiting user input is excluded. No compression credit or data deletion was used.

The [main-pipeline resource observer](../../artifacts/task3/gpu-study-v1/resource-observation-05/summary.json) captured 2,930 samples with no GPU-query errors. Sampled tracked-process peaks were **7.647 GiB aggregate RSS** and **1,134 MiB GPU memory**. Sampling can miss brief peaks. Device-wide utilization peaked at 82%, including other applications; it is not the study's exclusive utilization. These observations cover the core pipeline, not the later bounded checks, which retain their own execution receipts and traces.

## 9. Save and load the actors

Each actor directory contains a manifest and tensor-only weights. Its identity pins the species, architecture, representation, source dependencies, checksums, and inference settings. Actor exports are portable across supported execution devices. They are distinct from training checkpoints: actor files alone do not contain the critic, optimizer, league, and random states needed for exact continuation.

Explicit GPU loading in Python is:

```python
from zombie_sim.marl.model import MARLModel

human = MARLModel.load(
    "/home/fmeng/workspace/zombie_game_simulation/artifacts/task3/"
    "gpu-study-v1/candidate-04/training/actors/update-000004/human",
    parameters={"device": "cuda:0"},
)
zombie = MARLModel.load(
    "/home/fmeng/workspace/zombie_game_simulation/artifacts/task3/"
    "gpu-study-v1/candidate-04/training/actors/update-000004/zombie",
    parameters={"device": "cuda:0"},
)
```

Leaving out the device override loads the portable export on CPU. Keep the complete actor directory intact; modifying its weights does not redefine an installed model ID. Preserve the GPU environment record with experimental results even though deployment can use another supported device.

## 10. Install and enable the models in the framework

The core pipeline installs its final portable actors and records their immutable IDs in [installed.json](../../artifacts/task3/gpu-study-v1/candidate-04/installed.json): Human `marlHuman/ea720d5059a4fb8a16ca` and Zombie `marlZombie/45d11682c27d60c7420f`. Installing an actor does not make every deployment use CUDA. Model exports default to CPU unless an explicit device parameter is supplied.

For a manual GUI session after installation, inherit the pilot catalog and GPU interpreter:

```bash
export ZOMBIE_MARL_CATALOG="$MARL_STUDY/catalog.json"
ZOMBIE_SIM_PYTHON="$MARL_PY" ./simulate --workspace runs/marl-gpu-pilot gui
```

Choose the installed Human and Zombie models under **Configuration → Decision models**, validate the scenario, and launch. There is no global GUI device selector; configured model aliases or explicit assignment parameters determine neural placement. A converted Human starts the scenario's Zombie assignment, so configure both species defaults consistently. Per-agent `model_assignment` overrides take precedence.

The completed demonstration installed these exact actors through **Install and select**, verified both picker IDs, validated the independent three-agent scenario, and completed its two-second run in both the GUI and API with no browser page errors. Retained screenshots show the [installed model selection](../../artifacts/task3/gpu-study-v1/candidate-04/final-checks-02/gui/installed-models.png) and [completed world](../../artifacts/task3/gpu-study-v1/candidate-04/final-checks-02/gui/completed-world.png). This small interface check is additional to the 32-agent, 600-second training and evaluation worlds.

The [325-check final independent review](../../artifacts/task3/gpu-study-v1/pilot-runtime-recovery-review-v1/final-completion-report.json) verified the durable GUI history: five Human and two Zombie decisions from the exact trained actors, with zero model errors or fallbacks. It also confirmed all 137 production files unchanged, all 43 original failed-attempt files preserved, the original 24 ledger rows unchanged within the final 29-row ledger, and all recorded processes/owned groups gone.

To install a portable actor into an independent catalog explicitly:

```bash
MARL_DEPLOY_CATALOG="$PWD/runs/marl-pilot-deployment/catalog.json"
ZOMBIE_MARL_CATALOG="$MARL_DEPLOY_CATALOG" \
  "$MARL_PY" -m zombie_sim.cli marl install \
  "$MARL_STUDY/training/actors/update-000004/human" \
  --label "GPU pilot · Human"
```

For a Python simulation with explicit CUDA defaults, first provide a valid `scenario` dictionary and a fresh history path:

```python
import json
from pathlib import Path
from zombie_sim.engine import Simulation
from zombie_sim.marl.execution import configure_execution
from zombie_sim.marl.registration import install_behavior_model
from zombie_sim.policies import create_model

configure_execution("cuda:0", cpu_threads=1)
installed = json.loads(Path(
    "/home/fmeng/workspace/zombie_game_simulation/artifacts/task3/gpu-study-v1/candidate-04/installed.json"
).read_text())
human_cuda = install_behavior_model(
    create_model(installed["Human"]["model_id"], {"device": "cuda:0"}), "Human"
)
zombie_cuda = install_behavior_model(
    create_model(installed["Zombie"]["model_id"], {"device": "cuda:0"}), "Zombie"
)
scenario["human_model"] = human_cuda["model_id"]
scenario["zombie_model"] = zombie_cuda["model_id"]
simulation = Simulation(scenario, workers=1, history_path="gpu-pilot-runtime.sqlite")
try:
    simulation.advance_until(simulation.horizon, return_snapshot=False)
finally:
    simulation.close()
```

Retain the same catalog on reload and deliberately reconcile any existing per-agent overrides. `install_behavior_model` creates a configured behavior alias; the underlying portable actor remains usable on CPU. Put multiprocessing entry points inside `if __name__ == "__main__":` in an importable script.

The GUI launcher may reuse an existing service for a workspace. Changing `ZOMBIE_SIM_PYTHON` selects the interpreter for a newly started service; use normal stop/restart controls to replace an existing service. Catalog settings must reach both the service and its workers.

Ordinary simulation keeps model weights fixed. It updates the world and private recurrent memory, not neural parameters. Further learning creates a new trained, validated, exported, and installed artifact.

## 11. Preserve the complete experiment

Retain split/study manifests, recipes, all completed and failed histories, behavior versions, catalog, exported actors, checkpoints, selections, evaluations, traces, resource receipts, and environment lock. A recoverable training history needs the behavior versions that produced its actions, not just the newest actor.

References can contain absolute paths. A copied folder is not automatically a verified relocation: restore references through supported installation/recovery procedures and revalidate hashes. Exact runtime checkpoints also bind the executable framework build. No historical data was deleted or credited as compressed for this pilot.

Preserve SQLite sidecars with their database files. The completed GUI history retains committed data in `run.sqlite-wal`; copying only `run.sqlite` would omit that data. Its independent audit pinned the originals, copied DB/WAL/SHM together, consolidated only the copy, inspected a clean immutable snapshot, and verified the originals unchanged. The [copy receipt](../../artifacts/task3/gpu-study-v1/pilot-runtime-recovery-review-v1/gui-history-copy/copy-receipt.json) documents that procedure. Do not open a main database with `immutable=1` while ignoring a nonempty WAL.

## 12. Start an independent future GPU study with the general CLI

Use this route for a new independent experiment, not to resume candidate 04 or replace a refused admission. The general implementation is [marl/cli.py](../../src/zombie_sim/marl/cli.py); its `marl prepare` command is different from the specialized `scripts/task3_gpu_study.py prepare` command. These examples have not been executed as an additional study.

First declare the objective, cases, training-seed replicates, update/decision target, checkpoint-selection rule and resource allocation. Measure representative complete training and inference workloads before approving a large run. The general CLI has dependency/device checks and a configurable free-disk floor, but **does not implement the pilot's 22-hour/213-GiB admission guard**. An independent run needs its own recorded budget and monitoring. Increasing `--decisions` alone is not a guarantee of convergence or balanced updates.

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

The recipe's 65,536-decision target is an example starting allocation, not a trained-capability threshold. Whole-world overshoot means this general command does not promise exactly eight updates or four per species. Check actual update counts, actor/critic steps, finite diagnostics and CUDA receipts. If the predeclared plan requires further updates, use a larger cumulative target with the completed checkpoint as shown in section 5; do not train on the held-out results. Multiple independent initialization seeds and adequately powered paired comparisons belong in a more thorough capability study.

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

Test execution inherits the frozen condition label, CUDA device and worker profile from its selection receipt. Compare completed reports using the cohort and individual-survival measures in section 8, retain failures, and use sections 9–10 to inspect/load/install the resulting immutable actors. Do not rerun sealed conditions to choose a better outcome.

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
