# TASK 3: Decision Model Testing Plan

**Status: proposed for review. The test suite and decision models are not implemented by this document.**

Prepared November 29, 2026, for the current step in [the project plan](zombie_game_plans.md#task-3-decision-making-modeling-for-humans-and-zombies): develop a dedicated test suite, with a full testing plan reviewed before continuing. The design under test is the [decision-modeling proposal](task_3_decision_modeling_proposal.md). The accompanying [test case matrix](task_3_test_case_matrix.md) specifies case families, fixtures, expected results and evidence.

## 1. Scope and intended assurance

Create an independent, executable specification for two role-conditioned recurrent policies, their neutral action/observation encoders, centralized and local critics, reward accounting, collection, PPO optimization, curriculum, self-play, hyperparameter selection, evaluation, deployment and recovery. Author and verify the test suite before developing the new model implementation.

The user has confirmed **this machine as the initial training resource**, with GPU/cloud scaling optional, and **cohort survival balanced with individual survival** as the first experimental objective. Other objective regimes remain explicitly separate experiments. Exact reward weights, tuning budgets and numerical thresholds below are proposed acceptance decisions, not implied approval of the model implementation.

The suite will distinguish four conclusions:

| Conclusion | Evidence required | What it does not establish |
| --- | --- | --- |
| The test suite is trustworthy | Valid catalog, independent analytic oracles, deliberately corrupted-result checks, runner failure/cleanup tests and traceability | That a model implementation exists or passes. |
| Software conforms to its specification | Real product outputs satisfy deterministic, mathematical, lifecycle, integration and procedural contracts | Optimality, convergence or superiority of a learned policy. |
| A trained artifact achieves specified capabilities | Replicated held-out outcomes satisfy the preregistered population/survival criteria | Performance outside the tested distribution or population scale. |
| An emergence hypothesis is supported | Defined behavior measurements, appropriate nulls, interventions and uncertainty estimates | That grouping must appear, or that proximity alone proves cooperation. |

Finite tests cannot prove universal correctness of an unrestricted neural policy or guarantee emergent cooperation. The plan supplies falsifiable contracts, independent reference calculations, adversarial cases and reproducible empirical evidence. A correct training pipeline can produce an ineffective policy; that is a capability failure, not automatically a software defect. An unsupported emergence hypothesis remains a valid scientific result when the analysis procedure is correct.

## 2. Ontology, existing tests and affected scope

### 2.1 Ontology assessment

No ontology redefinition is required to test the proposed models. Ontology v0.1 already permits shared parameters, private memory and replaceable decision models; training and rewards are outside its game semantics. Tests must preserve all existing action, visibility, lifecycle, timing, resource and recording contracts. [Ontology](../ontology/zombie_game_ontology_v0.1.md), especially sections 6–10, 13–17.

Important test premises are:

- Humans cannot reproduce or reverse-convert in ordinary v0.1 play. Cure changes infected to healthy, not the total Human count.
- Conversion preserves identity, life and stamina; retires the Human role/model/memory; drops inventory; and creates a fresh role-free Zombie controller. `NONE` is an encoder marker, not a persisted role.
- Death is permanent. A lethal bite does not subsequently infect or convert the victim.
- Actors receive local observations and their own memory; critics may receive training-only information. A hidden-state feasibility oracle cannot supply actor masks.
- Shared decision batches remain frozen until submission. Unequal action durations and equal-time precedence are semantic, not optimizer choices.
- One species' extinction is not necessarily a world terminal. Pending infected humans can repopulate zombies.
- Full recording and valid restart behavior apply to learning experiments as well as ordinary simulations.

Any later requirement for births, new communication semantics, physical shielding or other changed mechanics triggers the project's separate ontology-review and validation sequence before those expectations enter the suite. Fixtures may use legal parameter variations and controlled reachable states, but must label them; they cannot quietly weaken baseline mechanics.

### 2.2 Existing substrate and actual gaps

The existing [Task 2 suite](../tests/README.md) contains 544 catalog cases at inspection, including legacy learning/model tests, plus separate architecture and harness tests. This is an inventory, not a new passing execution result. Existing useful contracts cover time-aware rewards, frozen AEC batches, individual conversion boundaries, padding, private memory, tensor reload and actual PPO updates. [Existing learning cases](../tests/spec/systems.py), [architecture contracts](../tests/architecture/README.md).

| Finding / cause | Proposed testing change | Justification |
| --- | --- | --- |
| [suite.py](../tests/suite.py) explicitly lists Task 2 modules, tiers, request kinds and coverage groups | Separate Task 3 catalog, audit and runner entry point | New files will be discovered deliberately, without silently changing the old catalog. |
| [run_acceptance.py](../tests/run_acceptance.py) uses temporary per-case directories | Task 3 runner retains raw requests/responses, logs and artifact manifests in durable evidence directories | A report must not link to deleted files; failed runs must remain inspectable. |
| Existing `rl.*`/`training.run` operations describe the old single-agent PPO recipe, including its fixed budget | New versioned Task 3 adapter operations | Complete-world overshoot, faction credit and multi-agent training require their own contracts. |
| Existing model tests do not cover centralized-critic isolation, neutral candidates, tuning or league evaluation | New case families in the companion matrix | These are the main additional risks introduced by Task 3. |
| The user-edited project plan differs from its recorded Task 2 source pin | Preserve historical pins; review the diff and explicitly refresh provenance during approved suite work | A stale specification hash must not be hidden by automatic refresh or treated as an engine regression. |

The inspected project-plan SHA-256 is `4cd93dbd5b7309297b64aab71b131ac69733b002efa21104015d855be53ceb3a`; the existing [source manifest](../tests/source_manifest.json) records `7a43757cf2ea701ee67a1c8d6463e10be0d746c5e4a8f263ef1ec97742abdb6f`. This comparison identifies provenance drift; it is not a newly executed source-audit result. The modeling-proposal SHA-256 at inspection is `7c1eea089b30db359a9dae134ed12524eaf9dec927e9008956c188a4a67b534b`.

This step adds only the testing-plan documents. After approval, affected areas are new test/harness/oracle/fixture modules, new documentation and source manifests, and eventually a thin adapter to real model APIs. Production model, scheduler, action and storage changes are not part of test-suite authoring. Original tests and preserved evidence remain intact.

## 3. Proposed suite structure and execution contract

### 3.1 Files and ownership

The following paths are proposed, not currently implemented commands or APIs:

```text
tests/task3/
  README.md                    # Scope, tiers, evidence and execution instructions
  ADAPTER_CONTRACT.md           # Versioned request/actual-response interface
  requirements.json            # Requirement IDs and normative source anchors
  suite.py                     # Explicit case discovery and schema validation
  audit_suite.py               # Source/fixture pins, coverage and catalog audit
  run_acceptance.py            # Isolated execution and retained evidence
  source_manifest.json
  coverage.json
  spec/
    observations_actions.py
    policies_recurrence.py
    rewards_returns.py
    collector_lifecycle.py
    optimization.py
    training_tuning.py
    evaluation_emergence.py
    artifacts_resources.py
  oracles/
    temporal_rewards.py
    probabilities_losses.py
    population_statistics.py
    provenance.py
  fixtures/
    analytic/
    scenarios/
    corruption/
  harness/
    test_catalog.py
    test_runner.py
    test_oracles.py
    test_mutations.py
```

Use the existing standard-library `unittest` approach for the harness and independent scalar oracles. Product neural tests additionally require the approved learning environment. Independent oracles may use `Fraction`, `Decimal` and scalar math; they must not import production loss, reward, encoder or evaluation functions. Existing independently tested assertion utilities can be reused with explicit dependency pins.

A future `zombie_sim.testing_task3:create_adapter` will translate test requests to real model/collector/trainer/evaluator services. That adapter is an integration binding, not a replacement learner or miniature simulator. Suite authoring may define its interface and verify runner doubles, but must not create canned “passing” product responses.

### 3.2 Case records and coverage

Each concrete case contains a stable ID, requirement IDs, source sections, test tier, declared configuration, fixture hash, independent expected observations, tolerance policy, timeout/resource profile and required evidence. Parameterized instances retain readable suffixes such as role, action, backend or termination kind. The companion matrix contains **case families**, not a claimed final executable-test count; the authored catalog will enumerate every variant and uncovered requirement.

Required traceability groups are `SPEC`, `OBS`, `ACT`, `NET`, `TIME`, `COLLECT`, `OPT`, `TRAIN`, `TUNE`, `EVAL`, `EMERGE`, `ARTIFACT`, `SERVE`, `RESOURCE` and `HARNESS`. Also map all 29 action names, all ten species/role cases, each reward regime and every deployment/training lifecycle transition. A mapping entry alone is not coverage: require an assertion or independently evaluated postcheck capable of rejecting a specified defect.

Generated cases use published bounded seeds and constraints, retain the actual generated fixture, and preserve any reduced counterexample. Metamorphic tests complement hand-calculated cases; they do not replace an absolute oracle. The authoring audit rejects empty selections, duplicate IDs, missing required fields, vacuous wildcards, unbounded generators and undocumented tolerances.

### 3.3 Adapter and evidence boundary

Retain the [existing adapter principle](../tests/ADAPTER_CONTRACT.md): send only the request to a fresh spawned child process. Expected results and assertions stay in the parent. Conceptual operations include `model.encode`, `model.infer`, `candidate.decode`, `collector.run`, `reward.integrate`, `returns.compute`, `optimizer.update`, `training.run`, `tuning.run`, `evaluation.run` and `artifact.restore`. These are names to freeze in the approved adapter contract, not requests to add all of them as public product APIs.

Responses provide raw facts: encoded tensors and masks, candidate/intent maps, probabilities/log probabilities, initial/final weight digests, gradients or captured scalar losses, event/decision timelines, controller IDs, policy-version assignments, data-access traces and artifact manifests. The parent independently checks them. A product-generated `passed` flag is never evidence. Mathematical unit operations and real-engine integration operations have separate case tags so a successful array calculation cannot stand in for a simulation run.

Large arrays/ledgers may be stored as hashed files under the case evidence root, with schema, dtype, shape, row count and digest. Validate finite values, size limits, path containment and required-file existence before reading. Masked logits can be omitted or represented with a mask; do not serialize NaN/Infinity as JSON. Reject missing records, duplicated row keys and dangling artifact references.

Use a new, non-overwriting directory `artifacts/task3-tests/<run-id>/`, with per-case inputs, raw outputs, stdout/stderr, assertion diagnostics, environment/source manifests, timing/resource observations and file hashes. Preserve successful and failed attempts. On timeout/crash retain the committed prefix and cleanup outcome; never manufacture a completed ledger. Explicitly identify redacted operational paths without removing semantic facts.

Process isolation and data-access guards test intended software interfaces; they are not an adversarial security boundary against arbitrary code running under the same operating-system account. Do not put genuinely sealed scenario data in training requests or training output directories.

### 3.4 Verdicts

- **Catalog/audit/harness success:** `product_conformance=NOT_RUN` unless a real product adapter was executed.
- **No adapter, or a supplied malformed/unimportable factory:** `NOT_RUN`, exit 2; retain startup/import diagnostics for a supplied factory. An explicit list operation may exit 0 while still saying `NOT_RUN`.
- **Connected product missing a required operation/dependency:** nonpassing `ERROR` or `NOT_IMPLEMENTED`, exit 1. Do not convert this into a passing skip.
- **Wrong actual result:** `FAIL`, exit 1. Unexpected exception, timeout or cleanup failure is `ERROR`, also exit 1.
- **All selected product cases pass:** `PASS`, exit 0, with scope explicitly `partial` or the named complete profile. Empty selections are errors.
- **Capability evidence below threshold:** capability gate not met, even if deterministic conformance passes.
- **Emergence not supported:** hypothesis outcome `NOT_SUPPORTED` or `INCONCLUSIVE`, alongside the separate procedural-conformance verdict.

Profiles define required gates in advance. Optional GPU checks may be outside the selected CPU profile; if explicitly selected with unavailable dependencies they fail rather than skip. Omitted large-scale/scientific gates remain visibly unqualified. A `tests/task3/harness` double is rejected as a product adapter.

## 4. Normative test decisions to freeze at review

These decisions make the modeling proposal executable as a specification. They are proposed refinements, not changes to the ontology.

| Decision | Proposed contract |
| --- | --- |
| Objective | Initial regime `alpha=0.25`, `eta=0.5`, `q_H=q_Z=0`, `beta=0`; include team-only `alpha=0` and individual-only `alpha=1` accounting tests. Other objectives use separately versioned manifests. |
| Population scaling | Both self and faction reward use fixed initial `N0`; never current survivors or current faction size. Require `N0>0`, `T>0`, finite weights, `alpha` in [0,1], `eta,q,beta>=0`, `tau>0`. |
| Update boundaries | Version 1 updates only after all collected worlds finish. Decision budget is a soft target with recorded overshoot; no mid-world policy replacement or stale pending action in the next update. |
| Loss reduction | Actor surrogate averages valid learning-faction decision rows; padding and burn-in are excluded. Team value loss counts each global faction boundary once. Preserve minibatch tails; record any deliberate nonuniform sampling/weights. |
| Recurrence | Actor state belongs to `(run, identity, species, controller generation)`; team critic state belongs to `(world, species)` and advances once per global boundary. |
| Advantage scaling | Reverse critic return normalization, combine self/team advantages with the declared weights, then normalize once per species update; singleton/zero-variance inputs remain finite. |
| Neutral action restrictions | The modeling proposal's headings, durations, quantity choices, construction grid and caps are versioned restrictions. Coverage means representability under those restrictions, not all continuous legal actions. |
| IPPO comparison | Local-only value inputs and full-world Monte Carlo faction targets, including consequences after actor death. The controlled centralized comparison uses the same targets and actor/candidate architecture. |
| Resume minimum | Exact training resume at completed collection/update checkpoints is required. Mid-collection exact resume is a separately declared capability; unsupported partial progress is marked incomplete and restarted from the last supported boundary with both attempts retained. |
| Reproducibility | CPU reference stack and canonical inference order define exact replay. Scalar/batched floating outputs have declared tolerances; cross-device bitwise equality is not assumed. |
| Behavioral geometry | Require observation/candidate permutation properties where the encoder guarantees them. Do not require an arbitrary learned network to be rotation/reflection equivariant. Treat transformed-map behavior as a robustness measurement. |

For candidate permutations, compare probability assigned to each decoded intent, not merely the vector positions. The same inverse-CDF random draw need not choose the same intent after arbitrary order changes unless the sampler canonicalizes ordering. Tests must distinguish ordering-invariant distributions from deterministic sampled replay.

For neutrality, legal role/range/cost checks are allowed. Tactical restrictions such as “only approach a Doctor when infected” or “only Warriors intercept” are not. Check actual candidate coverage with constructed observations and record encoder inputs; do not rely only on searching source text for prohibited feature names.

## 5. Independent numerical reference fixtures

The suite will store these literal examples and their derivations. Reference arithmetic lives in tests, independently of the product.

### 5.1 Population and controller rewards

Use `N0=10`, `T=600`, six initial humans and four zombies; one human converts at 300 s and one zombie dies at 450 s. Set `eta=0.5`, `q=0`.

| Expected quantity | Independent result |
| --- | --- |
| Human integrated population | `(6*300 + 5*300)/(10*600) = 0.55` |
| Human terminal term and total `C_H` | `0.5*5/10 = 0.25`; total `0.80` |
| Zombie integrated population | `(4*300 + 5*150 + 4*150)/(10*600) = 0.425` |
| Zombie terminal term and total `C_Z` | `0.5*4/10 = 0.20`; total `0.625` |
| Converted Human controller score | `300/(10*600) = 0.05`; no Human terminal bonus |
| Its new Zombie controller, if it survives | `300/(10*600) + 0.5/10 = 0.10` |
| Final conservation | `5 Humans + 4 Zombies + 1 dead identity = 10` |
| Competition scores with `q=0.25` | `F_H=0.64375`; `F_Z=0.425` |

Run the accounting fixture directly on a literal event timeline and separately through real-engine scenarios producing the relevant lifecycle changes. These are different tests. A death just before, exactly at, and just after the horizon changes terminal credit according to authoritative event ordering; an event at the endpoint changes terminal population but has zero measure in the preceding time integral. Test cures, repeated exposure, initial infection and a surviving infected human at a short horizon separately.

The actual faction rate is `(N_f-q*N_opponent)/(N0*T)`; individual rate is `1/(N0*T)` while that controller survives in its species. Attach one terminal term only. Rewards after a Warrior's death may affect its earlier faction return, but cannot lengthen its own survival. A Human action never acquires Zombie future credit on conversion.

### 5.2 Semi-Markov returns

The reference uses the modeling proposal's duration-aware adaptation of generalized advantage estimation. The original estimator motivates the return construction; it does not establish correctness of this project's faction/lifecycle adaptations. [Generalized Advantage Estimation](https://arxiv.org/abs/1506.02438).

For `beta=0`, `tau=1/ln(2)`, durations `[1,2,1]`, rewards `[1,2,3]`, values `[0.4,0.5,0.6]` and a final terminal value zero:

- TD residuals are `[1.1,2.1,2.4]`.
- Trace factors are `[0.5,0.25,0.5]`; terminal continuation is masked.
- Advantages are `[2.45,2.70,2.40]` and value targets `[2.85,3.20,3.00]`.

Also test a bootstrap-only external cutoff, a terminal with a deliberately nonzero supplied next value that must be ignored, irregular rational times and a zero-time internal phase that must not create another physical reward interval. With positive `beta`, compare constant-rate integration against `rate*(1-exp(-beta*dt))/beta` and a discrete event at offset `u` against `exp(-beta*u)*event_reward`. Test the stable `beta→0` limit. Splitting intervals must preserve outcome returns; entropy regularization is tested separately and is not assumed time-partition invariant.

### 5.3 Probabilities, PPO and gradients

Logits `[ln(2), ln(3), 100]` with mask `[1,1,0]` must produce probabilities `[0.4,0.6,0]` and selected log probability `ln(0.4)` for the first action. Padding must remain impossible despite its large logit. For an eligible living idle actor, the candidate generator guarantees a valid wait. An all-masked input passed directly to the network/distribution layer raises a typed validation error; it cannot produce NaN or an arbitrary action. Ordinary serving may then use the engine's existing recorded fallback, but that is not a successful learned action.

For clipping `epsilon=0.2`, the surrogate is `min(ratio*A, clip(ratio,0.8,1.2)*A)`, following the clipped PPO objective. [Proximal Policy Optimization](https://arxiv.org/abs/1707.06347).

| Ratio | Advantage | Expected surrogate |
| --- | --- | --- |
| 1.3 | 2 | 2.4 |
| 0.7 | -2 | -1.6 |
| 1.3 | -2 | -2.6 |
| 0.7 | 2 | 1.4 |

Actor loss uses the negative surrogate. Check unchanged-weight ratios equal one; verify gradients by central finite differences in float64 away from clipping/nondifferentiable boundaries. Test masked-entry gradients, detached targets/old log probabilities, critic/actor parameter separation, gradient clipping and Adam's first update on a tiny analytically tractable parameter. “Weights changed” alone is insufficient: wrong-sign gradients also change weights.

Recurrent probes use a known small cell/parameter fixture to compare stepwise collection with sequence replay, including burn-in, padding, identity reset and conversion. Also exercise the real full network; the tiny probe is not a substitute for deployment integration.

### 5.4 Tolerances

Use exact equality for IDs, masks, counts, hashes, decoded typed intents, event order and rational semantic times. For scalar float64 reference calculations start with `atol=1e-10`, `rtol=1e-8`; finite differences use step `1e-6` and gradient comparison `atol=1e-6`, `rtol=1e-4`. For float32 neural outputs start with `atol=1e-6`, `rtol=1e-5`. Each test documents magnitude and near-zero behavior; these are not universal tolerances for arbitrary long traces.

Same-stack deterministic simulation continuation requires exact committed semantics and policy RNG continuity. If a proposed batch kernel's small numerical differences change sampled actions, probability tolerance alone does not qualify exact-replay equivalence. Retain canonical inference for the exact profile or introduce a clearly separate execution profile after review. Never broaden tolerances merely to hide a failing case.

## 6. Training and collection procedure tests

Use two worlds with unequal episode lengths and a pending long action when the decision target is reached. For the literal eight-decision fixture, A produces three decisions and B five; force the interleaving `A1,B1,A2,B2` so target four is reached before either world finishes, then drain both. Capture actor/critic parameter digests and all version assignments before every batch. Assert no optimizer step or actor-version switch occurs until both worlds terminate; count the actual overshoot. Restart cannot discard the slow world to manufacture the requested budget.

Collect every eligible controlled-faction member, all role cases and newly converted zombies where that faction is learning. Frozen opponents remain assigned for the whole episode. Team reward is integrated once per world interval; team recurrence and value loss are not multiplied by the number of actors in a simultaneous batch. Reordering AEC collection must preserve the frozen input set and authoritative batch semantics.

Trace validation checks one-to-one links among action decisions, selected candidate maps, actual intents, controller episodes, policy hashes, reward intervals and optimization rows. No future observation is available before its decision. No row is silently duplicated, lost, assigned to another identity, or replayed across species boundaries. Burn-in/padding do not contribute actor loss, and truncated sequence backpropagation is distinguished from an environment terminal.

Test optimizer schedules, KL-based stopping, entropy schedules, curriculum transitions and role exposure with injected deterministic measurement traces, then verify the real trainer emits and obeys equivalent traces. A synthetic trace tests orchestration, not learned capability. As a proposed refinement of the modeling proposal's approximate KL check, use `KL(pi_behavior || pi_current) = sum_a p_old(a)*(log p_old(a)-log p_new(a))` over the original valid candidates, averaged over valid decision rows separately per species after each epoch. A value strictly greater than 0.02 stops further epochs; equality continues, up to four epochs. Retain old full logits/probabilities or reproduce them from the immutable behavior network, original recurrent state and exact candidate map. A chosen-action old log probability alone cannot compute this full-distribution check. Stream the reduction if necessary.

Test teacher-free training in the main emergence arm: fail on utility-teacher calls, heuristic-score fields or an unrecorded imitation checkpoint. Keep the assisted arm explicitly versioned. A self-reported `initialization=random` flag does not substitute for initialization provenance and the actual call/data trace.

For the league, deterministic draws exercise the 50% latest / 30% archive / 20% utility selection intervals and endpoint conventions. Record an explicit startup policy when no historical checkpoint exists: redistribute the archive share to latest, yielding 80% latest / 20% utility until the archive is populated. This is a proposed orchestration detail. Archive files are immutable, hashes bind sampled opponents, and validation—not sealed tests—controls retention. Test converted-agent assignment in both Human-training and Zombie-training rounds.

## 7. Hyperparameter tuning and checkpoint selection

This is a separate tested procedure, even if the initial experiment uses fixed defaults. The no-search path must still record one declared configuration and its selection rule.

### 7.1 Proposed bounded tuning protocol

1. Freeze a search manifest before any trial: search-space version, algorithm/objective, scenario distribution, fixed training seeds, validation scenarios/opponents, budget per trial, checkpoint schedule, ranking rule, tie rule, retry policy and total resource ceiling.
2. Start with four configurations: learning rate `{3e-4,1e-4}` × PPO clip `{0.2,0.1}`. Keep other settings at the modeling proposal's values. Reward weights, task distributions and candidate vocabulary are scientific conditions, not hidden tuning knobs.
3. Use the same three declared training seed streams and the same validation scenarios for each candidate. A provisional pilot allocation is 100,000 learning decisions per species per seed/configuration, plus complete-world overshoot: nominally 2.4 million across four configurations, two species and three seeds. This is conditional on profiling and separate budget approval, not work initiated by this plan.
4. Evaluate at frozen completed-update milestones; select the nearest completed milestone at/after the declared decision target and record overshoot. Prespecify checkpoint opportunities so one trial is not favored by more evaluations. If the budget cannot support this search, preregister the one-configuration fixed-default path before results are inspected.
5. Rank each species separately by validation `C_f`, first averaging within each scenario-family/opponent cell, then applying equal family weights and the frozen opponent-mixture weights. Freeze a baseline reference chosen from a declared baseline set using validation before candidate filtering; measure the individual-survival guard against that same baseline with the same aggregation weights. Record these weights and the baseline artifact in the search manifest. Select checkpoint/configuration by that rule; break exact ties by a fixed configuration ID and earlier checkpoint, not wall-clock completion order.
6. Train/evaluate confirmatory replicates using the selected recipe and the modeling proposal's replication plan. Select the strongest comparison baseline from validation only, or preregister simultaneous comparisons against all baselines. Never choose the easiest or strongest-looking comparator after seeing final-test scores.
7. Freeze a selection manifest containing architecture/encoder/objective, configuration, all selected checkpoint hashes, normalization, baseline/opponent set, metrics, practical thresholds and analysis code hash. Only then permit the final-test evaluator to access sealed scenarios.

Short trials cannot establish the final ranking at larger budgets. If promotion/successive halving or Bayesian search is added, it needs an explicit additional tested selection rule; the first plan uses a bounded transparent grid to reduce untested orchestration complexity. Changing the search space after observing validation results is allowed only as a newly recorded search revision with its full cost retained. Sealed-test results never guide that revision.

### 7.2 Procedure falsification tests

Use a deterministic synthetic table where trial A has training/validation/test scores `0.9/0.4/0.95`, trial B `0.5/0.6/0.1`, and trial C `0.7/0.6/0.8`. With B preceding C in the frozen tie order, selection must choose B without reading the test column. Deliberately change only test scores, trial completion order or report filenames: the selection must remain B. These synthetic values are test fixtures, never experimental results.

Also use two validation families with unequal episode counts: family X has nine episodes and family Y one. Candidate A scores 1 in X and 0 in Y; B scores 0.6 in both. Equal family weighting selects B (0.6 versus 0.5), whereas incorrectly pooling all episodes would select A (0.9 versus 0.6). Keep the survival guard satisfied for both so this fixture isolates aggregation.

Guard test-data loading at the dataset-provider boundary and isolate sealed files from the trainer's configured directories. A training/tuning/normalization request for test scenarios or outcomes must fail before access and appear in a rejected-access trace. Verify content hashes and canonical scenario identities across splits so different seed labels cannot conceal an identical layout/task instance. Training normalization, curriculum promotion, archive retention and early stopping must use their permitted partitions only.

Inject a NaN score, missing replicate, crashed trial, exceeded budget, omitted failure and corrupted checkpoint hash. The result must preserve the attempt and cannot select it as a valid completed candidate. Permit infrastructure retry only under a predefined failure classification with the same config/seed and a new attempt ID; retain both attempts and resource use. Do not retry unlucky biological outcomes until they pass.

Enforce comparable actual decision budgets, recorded overshoot, validation opportunity counts and metric definitions. A candidate with fewer successful runs cannot silently benefit from dropping failures. Invalid-run handling must be decided before search: incomplete required replicates make that candidate ineligible; all failures remain in the study report.

## 8. Evaluation, statistics and emergence tests

### 8.1 Data and execution integrity

The evaluator must load the exact selected actor/encoder/normalizer hashes, disable training and preserve weights before/after all episodes. Use fresh private memory per episode, controlled seeded stochastic sampling by default, and the same sampling rule across compared models. A deterministic argmax comparison is a separate labeled condition. Test fixed, historical and independently trained opponents; cross-play cells identify both policy versions and scenario sets.

Different seeds alone do not establish distributional independence. Split by canonical scenario/layout instance and record out-of-distribution families separately: new layouts, role proportions, resource scarcity, population at fixed density, and crowding at fixed map size. Do not label a new random battle on a training layout as unseen-layout generalization.

Preserve distinction among initial identity cohorts, current species counts and controller episodes. Conversion counts as Human controller failure, Zombie entry and continued identity life. Censor only at a declared finite horizon or properly reported external interruption; a failed run is not a successful survivor. Check final counts against the ledger, and independently recompute interval population area, mortality, conversions, cures, actual healing and rejected-action rates.

### 8.2 Statistical calculations and decision rules

Verify statistics using small literal datasets and predetermined resampling-index fixtures before analyzing learned runs. Test pairing, seed grouping, means, quantiles, interquartile means, censoring, zero variance, missing cells and unequal group sizes. Implement the stated quantile interpolation rule explicitly. For confidence intervals, preserve paired model/scenario comparisons and the sampling design. When all training replicates use the same scenario IDs, independently resample training-replicate blocks and scenario blocks, applying common scenario indices across the resampled model/replicate blocks. Use nested per-replicate scenario resampling only when scenarios were independently drawn for each replicate. Supply deterministic index fixtures for both supported designs. Never bootstrap individual agents as independent worlds.

Duplicate every agent record in a fabricated world-level summary: the independent experimental sample count must not double. Permute input row order: reported results must be invariant. Swap policy labels: paired differences change sign. Alter a raw outcome after analysis: the provenance check must invalidate the report. Test both a literal bootstrap index list with exact expected quantiles and a seeded end-to-end resampler; matching only one random seed is insufficient to validate the algorithm.

The proposed medium-scale capability gate follows the modeling proposal: `Delta C_f >= 0.05` as a point improvement, paired 95% interval excluding zero, and no greater than 0.05 decline in mean initial-identity same-species survival duration divided by `T`. Distinguish the point-effect condition from the confidence condition: a lower confidence bound greater than 0.05 is **not** the same requirement. Use synthetic result tables at, above and below each boundary to test gate implementation.

Preregister primary comparisons and corrections for a family of claims; mark other measurements exploratory. For a joint superiority claim spanning `m` primary differences, propose Bonferroni-adjusted two-sided intervals with individual confidence `1-0.05/m`, alongside ordinary marginal 95% intervals. Thus a two-faction joint claim uses 97.5% intervals for its confidence gate; point-effect and survival-tradeoff criteria remain unchanged. This is an explicit proposed inference refinement, not an assertion that nominal bootstrap coverage is exact with few runs. Freeze the comparison family and interval method before final evaluation. Three training seeds are a pilot, five a proposed confirmatory starting point; neither count guarantees adequate power. Final sample-size selection uses pilot variance and the desired detectable effect before opening sealed tests.

If the confidence interval includes zero, classify evidence as inconclusive even if the point estimate is attractive. A below-threshold but statistically detectable gain does not pass the practical-effect gate. The test suite validates these decisions without requiring arbitrary stochastic learning runs to improve on every seed.

### 8.3 Emergence measurement and falsification

Use the proposed proximity graph (10 m edges, components of at least three members persisting at least 10 s at 1 s samples) with explicit membership-overlap rules. Before implementing the metric, freeze the component matching tie rule; propose maximum membership Jaccard overlap, threshold 0.5, with deterministic tie resolution, and record splits/merges rather than silently duplicating group lifetimes. Test sensitivity at the alternative thresholds in the modeling proposal. This is a descriptive research definition, not a new simulator group mechanic.

Literal tracks must include: a persistent mixed-role group; transient crossing; several agents attracted to one stockpile without helping; a chain-shaped component; split/merge; a death or conversion; and agents leaving/re-entering. Verify group duration, membership and role composition against hand-labeled outputs. Use independent traces for successful treatment/transfer/rally and for failed/missed/cancelled actions so interaction metrics cannot count attempts as benefits.

Test null-generation constraints and deterministic permutations, not just their p-values. Spatial/resource-conditioned nulls retain the declared covariates; a null that destroys bottlenecks cannot be reported as controlling for them. Role-label permutation is a descriptive analysis, whereas changing physical roles changes capabilities and is a distinct intervention.

Signal ablation begins at episode start and removes live signal features, signal-derived cache facts and signal-derived action candidates, while preserving the raw engine signal ledger. Test an agent that could navigate from an old report to ensure the cache cannot bypass ablation. Memory ablation must cover both the GRU and dated observation cache; otherwise state exactly which memory component was ablated. Test partner-shuffling and capability interventions as separate versioned conditions.

No case requires a particular learned formation to emerge. Procedural tests require faithful measurements, controls and evidence. The scientific result states which hypotheses are supported, unsupported or unresolved on the held-out data.

## 9. Deployment, restart, resources and regression

Test artifact registration through the real registry and ordinary simulation, not only a neural network's tensor loader. Exercise Human/Zombie defaults, per-agent overrides, converted-agent model choice, wrong-species rejection, plugin registration in worker processes, CLI/API selection and the GUI selectors after integration exists. Both actors must run without critic/trainer access. Remove critic files or make their loader raise during deployment; actor inference must still work.

Artifacts pin weights, applicable species, encoder/candidate restrictions, normalization, reward/scenario versions, model source dependencies and memory schema. Reject tampered/missing files, incompatible dimensions, invalid manifests and nonfinite memory. The existing legacy `LearnedModel.manifest()` interface concern in the modeling proposal is a separately tracked compatibility case, not a reason to weaken the new model's contract or change historical learner bytes during test authoring.

Compare an uninterrupted run with checkpoints before/after conversion, during movement/treatment, and after complete training updates. Preserve private actor memory, team critic state where supported, RNGs, optimizer moments, scheduler/curriculum state, league references and shard commit offsets. Inject crashes at write/rename/register boundaries; require recovery from a valid committed checkpoint and rejection of partially published bundles. Successful tensor reload does not qualify these cases.

For the minimum completed-update resume profile, interrupted partial collection is not claimed to resume exactly. It must preserve evidence, identify the last resumable checkpoint, and avoid counting abandoned rows as optimized data; rerun cost remains in the report. If full mid-collection resume is advertised, all pending actor/team timelines and worlds must be restored and qualified separately.

Resource tests use bounded fixtures, not a full disk or uncontrolled memory allocation. Inject ENOSPC/quota signals through the storage port; terminate a worker in its isolated process group; simulate a failed checkpoint write. Assert atomic state, no silent dropped trajectory, a retained error record and cleaned-up processes. Test streaming by increasing total decisions at fixed active buffer/worker limits and checking product buffer counters plus measured RSS; distinguish fixed memory buffers from disk history that must grow with retained evolution.

On the confirmed local machine, use CPU first and modest parallelism. The earlier inspection reported 24 logical CPUs and about 123 GiB RAM, no verified working NVIDIA driver, and no PyTorch in the inspected runtime environments. Recheck availability when suite execution is approved; do not infer current readiness from historical smoke results. No dependency installation or paid resource use occurs in this planning step.

| Execution profile | Intended scope | Proposed budget handling |
| --- | --- | --- |
| Harness/analytic | Catalog, exact oracles, mutations, runner failures | No GPU; normally seconds/minutes. Default 30 s per scalar case, explicit overrides for cleanup probes. |
| Core integration | Small real worlds, network inference, lifecycle, artifacts | CPU; start at 180 s per case, pin numerical-library threads. |
| Training mechanics | A few thousand decisions, real forward/backward updates, bounded search orchestration probes | CPU; declared per-case budget up to 30 min, calibrated before qualification. No superiority claim. |
| Pilot/scientific | Replicated learning, tuning, validation and held-out evaluation | Explicit study budgets after throughput/storage measurements; no unbounded CI job. |
| Scaling/full release | 128/256/1,000-agent checks and existing full baseline obligations | Separate forecast and storage reservation; report incomplete qualification if not executed. |

Timeouts are resource limits, not promises. Once a profile is frozen, timeout is nonpassing; changing it requires a recorded test-profile revision rather than retroactively calling the timed-out run a pass. Profile 1/2/4 environment workers before selecting parallelism; prevent nested process-pool oversubscription. Any optional GPU profile is added only when available and separately qualified.

The recorded full default baseline took about 10 hours and retained about 27 GB; that is historical evidence, not a Task 3 speed guarantee. [Recorded baseline](../docs/RESPONSIVENESS_FIXES.md#verification-records). Do not schedule it for every case or pretend a tiny fixture replaces it. The existing architecture documentation makes the original full baseline a separate release obligation. Preserve the old 544-case catalog and its assertions; run focused regressions while developing, then the required full architecture/acceptance/formal/differential and baseline gates for a full framework release. If only the Task 3 CPU profile is qualified, report that scope explicitly.

## 10. Verify the tests themselves

Before connecting the new product, require harness self-tests to detect each of the following deliberately broken outputs or procedure probes:

| Defect injected | Required detection |
| --- | --- |
| Missing parent array, empty wildcard, absent mandatory field or Boolean used as count | Schema/assertion failure, not vacuous success. |
| Hidden critic feature in actor tensor; signal fact surviving an ablation | Information-boundary failure. |
| Padding gets probability; candidate indices refer to another intent | Mask/codec failure. |
| Negative-advantage PPO clipping uses the wrong branch; wrong gradient sign | Independent numeric/gradient failure. |
| Fixed per-step discount replaces duration; team reward duplicated per actor | Return/accounting failure. |
| Human advantages bootstrap from Zombie value; team trace ends at one death | Lifecycle/credit failure. |
| Policy changes before a pending world finishes; tail minibatch disappears | Version/data-conservation failure. |
| Test metric influences selection; failed seeds disappear; baseline chosen after test | Tuning/evaluation procedure failure. |
| Agent rows are treated as independent study replicates | Statistical unit-of-analysis failure. |
| Changed weights/normalizer/source hash or missing checkpoint shard | Artifact-integrity failure. |
| Child leaks workers, hangs, raises during cleanup or returns a pass flag only | Runner error and nonzero status, retained diagnostics. |
| Raw files deleted but report still points to them | Evidence-integrity failure. |

Use test doubles only for these harness checks. Where mutation involves product behavior, first corrupt captured output or inject a controlled test hook; do not edit production files to manufacture evidence. After the product exists, add selected end-to-end fault injections so the complete detection path is exercised. Report exactly which mutants were detected; a mutation score on these named defects is not a proof that all possible bugs are detectable.

Audit ownership/import boundaries: fixture definitions and expected values do not call the production function under test. A real engine may execute an integration fixture; an independent test oracle interprets its resulting trace. Assert that requests sent to the adapter do not contain expected answers or hidden evaluation targets. Harness code and mutation fixtures are unavailable as legal conformance adapters.

## 11. Delivery sequence and approval gates

1. **Review this plan and the case matrix.** Approve or revise the test contracts, proposed defaults, tuning procedure, evidence policy and resource profiles. This is the current deliverable, as requested by TASK 3.
2. **Freeze sources and traceability.** Archive prior manifests, document the reviewed project-plan diff and record the approved model/test/ontology sources. Keep source refresh an explicit operation; no automatic acceptance in CI.
3. **Author the suite first.** Implement catalog, fixtures, independent oracles, case variants, durable runner and adapter contract. Verify the harness using known positive/negative records. Produce a generated coverage report and mutation-detection report; mark product conformance `NOT_RUN`.
4. **Retain first-red evidence.** With no product adapter, report `NOT_RUN`/exit 2. When a real adapter is connected but Task 3 operations are absent, retain explicit nonpassing results. Existing legacy tests may pass without implying the new models pass. Do not create fake implementation stubs solely to make assertions green.
5. **Review the completed suite.** Deliver authored cases, derivations, requirement mapping, harness/mutation results and known unimplemented contracts. The model implementation proceeds only under the separately reviewed implementation scope; suite approval is not blanket authorization for training or hardware spending.
6. **Implement and verify models against the frozen suite.** Preserve failures, resolve specification disagreements explicitly, and run core tests before costly learning. Never weaken tests merely to match an implementation.
7. **Qualify procedures and selected artifacts separately.** First establish training/tuning/evaluation correctness; then run the budgeted comparative study and assess the trained-artifact capability and emergence evidence. Retain unsuccessful runs and all selections.
8. **Deliver scoped release evidence.** Report exact source/artifact versions, selected and omitted profiles, actual pass/fail/error counts, resource usage and remaining limitations. Full framework release retains the existing regression and baseline obligations.

Proposed commands, available only after suite implementation, will follow this shape:

```bash
python -m unittest discover -s tests/task3/harness -v
python -m tests.task3.audit_suite
python -m tests.task3.run_acceptance --list
python -m tests.task3.run_acceptance --adapter zombie_sim.testing_task3:create_adapter --profile cpu-core --output artifacts/task3-tests/reviewed-run-001
```

The README will specify the actual provisioned Python executable and supported flags. The commands above are interface proposals, not claims that these modules currently exist or have run.

## 12. Review checklist and completion criteria

The test-suite authoring step is complete when every required matrix family has concrete cases, independent expected results and traceability; the harness rejects its named mutations and incomplete evidence; source/fixture pins and profile manifests are reviewed; and absent product behavior remains visibly unqualified. No number of catalog rows substitutes for those properties.

| Updated TASK 3 requirement | Where addressed |
| --- | --- |
| Create a comprehensive dedicated suite before models | Sections 1–4 and 11; complete companion case matrix; first-red evidence and separate product binding. |
| Justify model implementation correctness | Sections 4–6 and matrix OBS/ACT/NET/TIME/OPT/SERVE. |
| Justify training correctness | Sections 5–6 and matrix COLLECT/TRAIN/ARTIFACT/RESOURCE. |
| Justify hyperparameter-tuning correctness | Section 7 and matrix TUNE, including forbidden test access and deterministic selection fixtures. |
| Justify model-testing procedures | Section 8 and matrix EVAL/EMERGE; independent statistics, cross-play and sealed selections. |
| Cover related/subsequent work | Sections 9–11: checkpointing, deployment, recovery, regression, resources and evidence retention. |
| Provide the full plan before continuing | These documents are proposed for review; test-suite and product implementation have not begun in this step. |

The requested review is of this testing plan, including its proposed specification refinements. The confirmed local-resource and cohort-first preferences are retained. The next authorized stage, after approval, is **test-suite authoring and validation**, not full model training.
