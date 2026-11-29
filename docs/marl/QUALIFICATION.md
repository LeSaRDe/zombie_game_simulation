# Task 3 qualification

The implemented models and their training procedures pass the declared **CPU qualification scope**. The [consolidated release receipt](../../artifacts/task3/qualification/release-cpu-final.json) records exact evidence hashes, retained failures and their verified resolution. Large-scale release and learned capability remain unqualified.

## Separation of implementation and acceptance tests

The user approved the testing plan and matrix and updated Task 3 to model development. An independent author created the executable suite before production implementation. Its semantic freeze receipt is SHA256 `984b561dd249be022f59adccd53a4fb412d9658f01b01663b93f84be4341cd21`; the frozen product catalog digest is `0337b3c5fda80986e12f0112636d2a76dd03fc357091b5ab587c9e472a3101b1`.

The author reported 280 concrete product cases covering 108 product families and 29 action witnesses, plus eight harness families. Harness qualification passed 14 tests and detected 37 controlled defects. Before the adapter existed, the product run correctly reported `NOT_RUN` and a nonzero exit. These are harness results, not evidence that production models pass.

Root and both model implementers kept dedicated suite contents unopened throughout implementation. They used the approved proposal, ontology, public framework contracts and independent development checks. The implementation freeze and later acceptance reports are retained under `artifacts/task3` and `artifacts/task3-tests`.

The [implementation freeze](../../artifacts/task3/implementation/implementation-freeze.json) has SHA256 `a2db8be3bada0928ef87c101740222ef34f55fd3156c52e34f96f2fe35499bd8`. Acceptance bindings and fixes were made only after that freeze. Frozen case assertions were not weakened. The final runner checks the source snapshot before and after execution; an overlapping event-accounting edit invalidated `final-cpu-v1`, which is retained as an aborted attempt. `final-cpu-v2` passed all 278 selected Task 3 cases and the completed framework checks, then was stopped for a budget-admission correction found in final review. `final-cpu-v3` is the subsequent frozen-source run.

## Ontology and compatibility

No ontology amendment was needed. Models implement the existing local-observation/private-memory decision interface and propose existing typed actions; the engine still admits actions and applies all biological, role, geometry and timing rules. Global critic information is confined to training. No infection, conversion or combat law was changed.

The old `learning.py` and `policies.py` are byte-preserved; [their hash receipt](../../artifacts/task3/implementation/legacy-source-preservation.json) records this explicitly. The old 544-case acceptance catalog remains intact. Its requirements-file pin was refreshed after reviewing the user's updated plan: the changed text activates Task 3 and updates the separate presentation task, while Task 2 mechanics are unchanged. [The review and exact plan diff](../../artifacts/task3/framework-plan-pin-review/review.json) are retained. That initial refresh changed only the plan pin. The historical formal package's provenance remains historical; the new plan was not silently substituted into that package.

The final differential verifier also needed an [exact provenance-chain review](../../artifacts/task3/differential-provenance-review/review.json). Its previous current-manifest entry predated an already committed plan-metadata refresh. The archived manifest was retained in the trusted chain and the current manifest appended; their JSON differs only in `source_plan_sha256`. Old plan bytes were recovered exactly from Git and pinned beside the approved current plan. Only the verifier's two trusted-source tuples and its corresponding legacy source pin changed. An AST comparison confirms that projection, scenarios and behavior assertions are identical. No wildcard trust or ontology edits were introduced.

## Environment and development checks

The local training environment uses Python 3.12 and PyTorch 2.5.1 CPU. The machine reports 24 logical CPUs and approximately 123 GiB RAM. CUDA is not available through this environment. GUI and ontology dependencies are installed in the same environment; no cloud resources were used.

Development checks exercised actor/critic gradients, both species' actor exports, all 29 candidate action kinds, exact same-profile artifact reload, actual movement admission, physical-time reward arithmetic, conversion-controller boundaries, local-information isolation, MAPPO and IPPO optimization, and completed-update continuation. Two-process complete-world collection was also exercised. These checks do not replace the independently frozen acceptance suite.

The GUI TypeScript/Vite build passed. The architecture and pipeline SVG diagrams were rendered and visually checked. Catalog discovery was checked without importing PyTorch. The genuine six-agent/ten-second preflight with historical utility policies completed in approximately 0.65 seconds; this is a simulator baseline, not learned-policy training throughput.

## Acceptance and framework regression

Status: **PASS for the declared CPU scope**, on product build `4a68791322abee662a2b3a780496071398635e83452dedb2f5056aec0f111b54`.

| Check | Final result |
| --- | --- |
| Task 3 CPU, training, integration and browser cases | 278/278 selected cases pass; 280 exist overall |
| Existing framework acceptance | 543/543 selected unique cases pass; 544 exist overall |
| Architecture | 146/146 pass |
| Task 3 harness | 14/14 pass; 37/37 controlled defects detected |
| Legacy harness | 58/58 pass |
| Formal harness | 8/8 pass |
| Differential fresh/checkpoint/journal comparisons | 72/72 default corpus and 6/6 custom corpus pass |
| Additional full-trial budget-admission probes | 17/17 pass |

The 543 legacy cases comprise 494 core, two statistical, one training, 38 browser, two performance, one lifecycle-accounting, two policy and three formal-acceptance cases. The sole omitted legacy case is `BASELINE_full_default_model_run`. The Task 3 omissions are the separately budgeted scaling profile and optional mid-world training resume. No skipped case was counted as a pass.

The [frozen-source combined attempt](../../artifacts/task3/qualification/final-cpu-v3/qualification.json) retained three failed commands: the browser command had one missing-`pyarrow` dependency error, and both differential commands stopped at stale provenance pins before behavior comparison. PyArrow 26.0.1 was installed from the project's declared dependency range and [the Parquet export case passed on rerun](../../artifacts/task3/qualification/parquet-dependency-recovery/report.json). After the verifier-only review above, [both differential corpora, the legacy audit and the 58-test harness passed](../../artifacts/task3/qualification/differential-provenance-recovery/report.json). Product sources remained unchanged throughout these repairs. The consolidated receipt checks those conditions and unique case coverage; it does not overwrite the failed original attempt or count reruns twice.

The historical 1,000-agent/1,800-second baseline report is not a new Task 3 pass. The selected framework checks do include a short 1,000-agent GUI/CLI comparison and 1,000/10,000-entity rendering checks; these have narrower scope than sustained model-training or full-world scaling.

The reproducible combined command is:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv-training/bin/python \
  scripts/qualify_task3.py --framework \
  --output artifacts/task3/qualification/new-unique-run
```

The output must be new. Local HTTP/browser checks require an execution environment that permits localhost sockets. The wrapper retains command logs, return codes, hashes and the full source snapshot, and rejects a changed source snapshot. Its selected scope includes `cpu-core`, `cpu-training`, `integration` and `browser`; it does not select `scale` or `optional-mid-resume`.

## What qualification found and corrected

The retained early failures were used to correct both product defects and adapter integration mistakes after the implementation freeze. Material product fixes include:

| Cause | Correction and verification |
| --- | --- |
| Distinct exact engine times can round to the same floating value | Retain exact boundary time/revision, use boundary identity for terminal accounting, and avoid treating a floating timestamp as unique. Real collection/training now completes. |
| Multiple world workers can publish the same frozen behavior artifact concurrently | Serialize publication and reuse the verified immutable artifact. Two-worker drain/accounting checks and the 1/2/4-worker CLI runs pass. |
| A training history must identify the actual frozen behavior model, including private memory | Persist immutable behavior assignments and catalog entries. Ordinary runtime restart reproduces events, world state, memories and random draws. |
| Source, normalization, applicability and artifact identity must agree | Strengthen artifact/checkpoint verification and preserve declared inference overrides. Tamper and incompatible-resume cases reject altered inputs. |
| Location-only or expired signal records cannot invent an authenticated target or be retransmitted as live evidence | Keep dated navigation memory separate from live signal provenance and exact candidate intent encoding. Observation and candidate checks exercise these distinctions. |
| Selection and statistical summaries must preserve declared worlds, families, baselines and replicates | Enforce complete distributions, equal-family aggregation, validation-only selection and durable charged tuning attempts. Numerical, leakage and tuning-resume checks cover these paths. |
| Tuning admitted a full trial when the remaining budget was smaller than its nominal target | Require the full declared target before admission and record it in the attempt; charge world-drain overshoot before the next trial. [Seventeen additional probes and six existing tuning cases](../../artifacts/task3/implementation/tuning-budget-final/report.json) passed, including actual call-site checks that insufficient budget never starts training. |
| Completed healing amount is stored on the action occurrence rather than every action-result event | Resolve realized healing from the matching occurrence when analyzing history. Evaluation and CLI grouping use those completed effects. |

Some initial failures were binding errors: the browser probe needed a session cookie, the legacy executable comparison needed the same normative provenance files, and standalone multiprocessing probes needed a main guard. These attempts are retained rather than presented as product passes. Exploratory framework/browser runs that overlapped changing source were invalidated; the combined frozen-source run is the release evidence for the declared CPU scope.

## Fresh training, continuation and deployment

The [final pipeline report](../../artifacts/task3/implementation/final-pipeline-v2/report.json) was produced on framework build `4a68791322abee662a2b3a780496071398635e83452dedb2f5056aec0f111b54`, with an isolated model catalog:

- A 64-decision target completed 76 learning decisions (Human 57, Zombie 19), three whole worlds and two updates. CLI wall time was 13.85 seconds.
- A completed-update checkpoint restored both actors, both critics, all optimizer states and global random state exactly. Continuing to a cumulative target of 128 completed 132 decisions and three total updates; prior checkpoints and update records remained unchanged. The continuation CLI took 10.39 seconds.
- Frozen actors completed three development evaluations at seeds 41001–41003. Their identical easy-scenario outcomes are pipeline evidence, not evidence of improved decisions.
- Both actors were exported and installed by CLI. A normal simulation checkpoint at two seconds continued to ten seconds with identical world, events, memories and random draws over 44 decision records.

Final smoke actors are under `artifacts/task3/implementation/final-pipeline-v2/training/actors/update-000003/{human,zombie}`. They have received optimization updates, but have **not** passed a learned-capability gate. Training checkpoints and the isolated catalog are alongside the run; retain them with its behavior artifacts for recovery.

Both exports are also installed in this checkout's default catalog as **CPU smoke only · Human** and **CPU smoke only · Zombie**, with IDs `marlHuman/81b2b278090138f9cb07` and `marlZombie/9181dbbd29d78d84ee29`. The catalog and large artifacts are local runtime outputs, excluded from version control.

The [GUI verification ledger](../../artifacts/task3/implementation/gui-install-final/verification.json) links the accepted fifth probe. It installed both fresh trained actor artifacts through the visible form, selected them, validated the configuration and launched a three-agent world. Both the GUI and API confirmed completion, with no page errors. Earlier probe mistakes and a premature completion receipt are explicitly invalidated or classified separately in that ledger. The [installation screenshot](../../artifacts/task3/implementation/gui-install-final/attempt-5/installed-models.png) and [completed world](../../artifacts/task3/implementation/gui-install-final/attempt-5/completed-world.png) were visually inspected.

## Measured CPU worker behavior

The [worker profile](../../artifacts/task3/implementation/worker-profile-final/report.json) used the same six-agent, ten-second recipe, seed and requested 64 learning decisions, one tensor-library thread per environment, and isolated output/catalog paths. Timing includes CLI startup.

| Environment workers | Wall seconds | Actual learning decisions | Overshoot | Updates | Retained bytes |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 13.475 | 76 | 12 | 2 | 96,802,451 |
| 2 | 14.436 | 96 | 32 | 2 | 137,454,632 |
| 4 | 10.281 | 105 | 41 | 1 | 94,492,796 |

These are single measurements on a host also performing qualification. Four workers finished more decisions in the first Human collection wave and reached the target before a Zombie update. Different completed-world work and update counts prevent an equal-data learning comparison or general speedup claim. One worker remains the conservative default; larger runs require a fresh throughput and storage forecast.

## Scope not qualified

The 1,000-agent/1,800-second baseline, medium/large-population scaling and full framework release are **not qualified** by these CPU checks. The approved testing plan treats them as separate forecast/storage budgets; the historical approximately ten-hour/27-GB baseline was not rerun or counted as a new pass. Optional GPU execution and mid-world training resume are also unqualified. Version 1 supports exact continuation at completed optimizer updates after all collected worlds finish, plus the existing fixed-policy simulation restart.

The provisioned environment and exact dependency versions are retained in [environment-requirements.txt](../../artifacts/task3/implementation/environment-requirements.txt). Replay claims apply to the tested CPU/software profile; no cross-device bitwise claim is made.

## Scientific claims

No short pipeline run establishes policy superiority, useful emergent cooperation, or generalization to large populations. Confirmatory claims require the declared validation selection, sealed evaluation, independent training replicates, paired uncertainty, effect-size threshold and individual-survival guard. Large-scale research training and optional GPU qualification are separate measured budgets.
