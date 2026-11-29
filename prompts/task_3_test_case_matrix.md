# TASK 3: Proposed Test Case Matrix

**Status: review specification, not an implemented suite or execution report.** Read with the [full testing plan](task_3_testing_plan.md) and [modeling proposal](task_3_decision_modeling_proposal.md).

IDs below name stable case families. Suite authoring will expand their required variants into concrete case IDs, fixture hashes, source anchors, tolerances and profiles. No listed case is claimed to have run. The matrix describes input, independent expected behavior and retained evidence; product-generated pass flags do not satisfy it.

Evidence abbreviations: **I/O** = request and raw response; **trace** = event/decision/version/access records; **math** = test-owned calculation with actual intermediate values; **artifact** = immutable file manifest and hashes; **report** = independently checked analysis output; **process** = exit/timeout/cleanup observations. Each case also retains its source/environment/configuration identity.

## SPEC: specification and configuration

Source: modeling proposal sections 3–4, 7–8; testing plan sections 2–4.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-SPEC-001 | Valid minimal Human and Zombie configurations; each role plus absent role | Resolve declared applicability, one species actor per agent, no fictitious persisted `NONE` role. I/O. |
| T3-SPEC-002 | Invalid weights, nonpositive horizon/population/trace timescale, NaN/Infinity, Boolean counts, unknown settings | Reject before allocation or training with a field-specific error; no fallback to an undeclared configuration. I/O/process. |
| T3-SPEC-003 | Change objective, encoder cap, action grid, scenario physics or split contents | Change the relevant experiment/semantic manifest hash; never retain a stale identity. Execution-only changes remain distinguished from semantic changes. Artifact. |
| T3-SPEC-004 | Proposed scenario attempts births, revival, automatic role change or a new signal alphabet without extension | Reject unsupported semantics; an encoder setting cannot change ontology rules. I/O. |

## OBS: local observation encoding and information boundaries

Source: ontology section 8; modeling proposal section 6.1.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-OBS-001 | Literal self, neighbor, object and signal fields with known scales, missing fields and actual zeros | Tensor positions, units, clipping and presence masks match the test-owned schema. I/O/math. |
| T3-OBS-002 | Two authoritative worlds differ only in unseen agents/geometry and opponent private memory; supplied local observation equal | Actor tensors, candidates and probabilities equal; no global-query call. Critic may differ. Trace/I/O. |
| T3-OBS-003 | Inject model-assignment paths, raw IDs, utility scores and unrelated bookkeeping fields | Excluded fields cannot affect neural features/probabilities; typed references still resolve correct targets. I/O. |
| T3-OBS-004 | Shuffle entity dictionaries; consistently rename IDs without cap-distance ties | Align by typed intent/entity correspondence; pooled actor representation and intent probabilities agree within declared tolerance. I/O. |
| T3-OBS-005 | Empty inputs; exactly/above 64 agents, 64 surfaces, 32 objects, 32 signals and 128 cached records | Valid empty encoding; documented cap selection; exact observed overflow diagnostics; no invisible count leakage. I/O. |
| T3-OBS-006 | Partial barrier surfaces, dated reports, expired signals and remembered moving targets | Do not reconstruct unseen corners or treat stale coordinates as current visibility; ages/provenance preserved. I/O/trace. |
| T3-OBS-007 | Fit normalizer on training values with mean 2; feed extreme validation/test values | Fit state depends on training only; evaluation leaves its digest unchanged. I/O/artifact/access trace. |

## ACT: neutral candidates, masks and typed actions

Source: ontology sections 9–13; modeling proposal section 6.2.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-ACT-001 | Independent legal witnesses for all 29 action names across both absent-role and eight specialized-role cases | Each action is representable when its witness permits it; decoded intent enters the real engine. Coverage and actual action trace. |
| T3-ACT-002 | For applicable actions, vary wrong species/role, cooldown, stamina, inventory/charges and distance around legal bounds | Mask only locally known impossibilities; exact boundary behavior follows ontology. Do not assert every failure dimension applies to every action. I/O/trace. |
| T3-ACT-003 | Enumerate declared heading/duration, wait/rest, resource-quantity and construction-grid choices | Exact allowed templates, deduplication and role-fixed durations; no undeclared tactical pruning. I/O with test-owned expected parameter sets. |
| T3-ACT-004 | Identical observation, hidden gate/build occupancy changed | Candidate remains locally identical; engine may reject authoritative admission. No hidden feasibility call. I/O/trace. |
| T3-ACT-005 | More than 128 candidates, several nonempty action kinds, extreme unused utility metadata | Retain a representative of every nonempty supported kind and wait; report dropped candidates; no utility-ranked cap selection. I/O. |
| T3-ACT-006 | Codec round-trip with rational times, paths, quantities, payload timestamps and distinct typed targets | Decode exact original intents; float features are not used to reconstruct lossy authoritative parameters. I/O. |
| T3-ACT-007 | Permute candidate order and alter padding; replay stored rollout candidates after the generator changes | Probabilities align by intent; padding has zero probability; PPO uses the original recorded candidate set. Sampling equality requires canonical-order profile. I/O/trace. |
| T3-ACT-008 | Healthy/infected humans, Warriors and non-Warriors observe comparable targets; trap tactical-generator calls | Neutral proposals do not impose Doctor rendezvous, interception, flight or formation objectives. Capability differences remain legitimate. I/O/call trace. |
| T3-ACT-009 | Rotate/reflect an axis-aligned compatible map and candidate fixture; separately run learned policy on transformed worlds | Candidate geometry transforms correctly where the grid permits; learned policy robustness is measured, not required to be equivariant. I/O/report. |

## NET: actor/critic parameters and recurrent state

Source: modeling proposal sections 4, 6.3 and 8.2.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-NET-001 | Multiple roles/identities per species; update only Human actor parameters | Within-species shared parameter storage; Human/Zombie storage disjoint; Zombie digest unchanged. Parameter/optimizer trace. |
| T3-NET-002 | Interleave two agents through one model instance, then compare isolated inference with identical inputs/RNGs | Same per-agent outputs; no aliased/private-state leakage; caller input memory remains unchanged. I/O. |
| T3-NET-003 | Known recurrent-cell weights; sequence replay versus stepwise inference with burn-in and padding | Matching valid-step outputs; padding/burn-in excluded from actor loss; no gradient across detached/true episode boundaries. Math/gradient trace. |
| T3-NET-004 | Several agents decide simultaneously, one later dies/converts | Team GRU advances once per unique world/faction boundary, survives individual lifecycle changes; actor GRUs use their own timestamps. Trace. |
| T3-NET-005 | Critic-only backward pass with detached focal actor history; remove critic access at deployment | Critic loss has no gradient into actor parameters/history; deployed actor uses no critic inputs/files. Parameter/gradient/data-flow trace. |
| T3-NET-006 | Batch and scalar inference with distinct supplied RNGs, roles and memories; swapped processing order | Corresponding probabilities/memory agree; no extra RNG consumption or state aliasing. Exact-profile sampled intent equality tested separately. I/O/RNG trace. |
| T3-NET-007 | Wrong-species artifact, invalid hidden-state size, corrupt finite JSON envelope | Reject incompatibility before altering state; fresh memory only at documented initialization/reset. I/O/artifact. |

## TIME: outcomes, physical time and faction credit

Source: modeling proposal section 7; testing plan section 5.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-TIME-001 | Ten-identity, 600 s conversion/death example from the testing plan | `C_H=.80`, `C_Z=.625`; controller scores `.05/.10`; every interval and terminal term correct. Math/event trace. |
| T3-TIME-002 | Split/recombine intervals at action/lifecycle times; include a reward event exactly at a split | Identical integrated outcome and each discrete event counted once using ledger identity/cursors. Math. |
| T3-TIME-003 | Irregular `[1,2,1]` durations and the literal GAE fixture | Residuals `[1.1,2.1,2.4]`, advantages `[2.45,2.7,2.4]`, targets `[2.85,3.2,3]`. Math. |
| T3-TIME-004 | Positive-discount rate/event fixture and beta near zero | Correct within-interval discount and stable undiscounted limit; fixed-per-decision discount mutant rejected. Math. |
| T3-TIME-005 | `N0=3,T=10`: 2 humans/1 zombie; Human A dies at 2; others survive; eta=.5 | `C_H=17/30`, `C_Z=1/2`, `S_A=1/15`; alpha=.25 zero-baseline combined full return for A at time 0 is `53/120`. Math. |
| T3-TIME-006 | Controller death, conversion, horizon, external pause and collection-only chunk boundaries | Correct distinct masks; no Zombie individual bootstrap into Human return; faction credit persists; bonus once. Math/trace. |
| T3-TIME-007 | Same event stream represented with different simultaneous actor counts | One faction reward event/value target per world boundary; actor reuse does not multiply the faction ledger. Math/trace. |
| T3-TIME-008 | Cure, repeated exposure, failed attack, successful life-capped healing and starvation | Principal outcome reward counts actual population/survival consequences, not attempts or invented cure/damage bonuses. Legacy shaped rewards remain separate. Math/trace. |
| T3-TIME-009 | Scale population with replicated independent groups; compare alpha=0/1 and mixed weights | Fixed `N0` scaling preserves declared marginal self/ally tradeoff; survivor-count denominator mutant rejected. Math. |

## COLLECT: simulator lifecycle and complete-world collection

Source: ontology sections 6, 14 and 16; modeling proposal sections 7.2 and 8.2–8.3.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-COLLECT-001 | Reverse AEC ordering for a shared batch with contention and reciprocal attacks | Observations frozen before submission; actual engine admission/arbitration preserved. World/decision trace. |
| T3-COLLECT-002 | Multiple identities and every role; some become busy/idle or die | Exactly eligible controlled actors contribute decisions; no first-identity-only selection; no dead-agent decisions. Roster/trace. |
| T3-COLLECT-003 | Human converts while busy, in Human-learning and Zombie-learning rounds | Old episode/action ends, reservations released, fresh role-free Zombie memory; correct frozen opponent/learner artifact for the round. Trace. |
| T3-COLLECT-004 | Last zombie dies while a living infected human will convert later | World and Zombie faction timeline continue; later conversion enrolls a new controller and preserves earlier Zombie faction consequences. Trace. |
| T3-COLLECT-005 | Treatment finishes just before/exactly at conversion; lethal bite and death-before-deadline | Real ontology ordering governs cure/conversion/death; no revived or doubly enrolled identity. Event/RNG trace. |
| T3-COLLECT-006 | Worlds A/B yield 3/5 decisions; force `A1,B1,A2,B2` to reach target 4 before either finishes; pending long action | Collect all 8 and overshoot 4; stop new worlds; no optimization/publication until both finish. Trace/counters. |
| T3-COLLECT-007 | Pause/resume a live world; inject an old-policy shard into a later update | Resume with original behavior version; reject mixed/stale ownership; no silent row deletion. Trace/artifact. |
| T3-COLLECT-008 | Horizon during a long action; all dead; only one faction absent | Correct world terminal reason, pending occurrence retention, reward masks and individual/faction timeline endpoints. Trace. |

## OPT: probabilities, losses and optimizer behavior

Source: modeling proposal sections 6–8; testing plan sections 4–5.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-OPT-001 | Masked logits `[ln2,ln3,100]`; all-masked raw network input; eligible actor candidate generation | `[.4,.6,0]`, correct log-prob/entropy; raw all-masked input raises typed error; generator retains wait; recorded engine fallback is not a learned success. Math/trace. |
| T3-OPT-002 | Four positive/negative-advantage clipping examples | Correct surrogate branches and actor-loss sign; finite-difference gradients away from kinks. Math/gradients. |
| T3-OPT-003 | Identical old/new weights then controlled perturbation | Ratio one initially, correct nonzero new-logit gradients; no gradient through old logits, old log probabilities or advantages. Math/gradient trace. |
| T3-OPT-004 | Tiny scalar Adam update and large known gradient vector | Correct moments/update direction, declared epsilon, norm clipping and finite resulting weights. Math/state trace. |
| T3-OPT-005 | Self/team advantages with deliberately unequal scales and nontrivial value normalization | Restore reward units, mix first, normalize once; singleton/constant arrays finite. Separate-normalization mutant rejected. Math. |
| T3-OPT-006 | Sequences with padding, burn-in, unequal lengths and a final short minibatch | Correct loss denominators; every valid row used as scheduled; tail retained; no cross-controller recurrence. Trace/math. |
| T3-OPT-007 | Team boundary shared by many actors; individual value heads reference different times | Team loss counted once and correct global embedding attached to each focal value target. Trace/math. |
| T3-OPT-008 | Full old/current categorical distributions on recorded candidates; per-species epoch KL below/at/above .02 | Compute `KL(old || current)` with independent oracle; stop further epochs only above .02; equality continues; maximum four. Reject selected-log-prob-only evidence. Math/trace. |
| T3-OPT-009 | Different learned action durations with entropy on/off; inject NaN loss/gradient | Outcome scores exclude entropy; diagnostics expose decision-frequency bias; nonfinite optimization stops before artifact publication. Trace/report. |

## TRAIN: curriculum, league and training orchestration

Source: modeling proposal section 8; testing plan section 6.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-TRAIN-001 | Real small-network training with controlled seeds and recorded optimizer inputs | Actual forward/backward steps, finite losses and expected parameter changes; truthful decision/episode/update counts. I/O/trace/artifact. |
| T3-TRAIN-002 | Curriculum RNG draws and deterministic stage/retained-task validation results | Declared mixture and promotion guard obeyed; a retained-task regression blocks promotion; no test-data lookup. Trace. |
| T3-TRAIN-003 | Principal emergence arm with teacher/heuristic APIs trapped | Random initialization provenance; no imitation labels/checkpoint or tactical-score input. Utility opponents are still allowed. Access/call trace. |
| T3-TRAIN-004 | League draws just below/at/above .5 and .8; archive empty | Exact 50/30/20 selection; declared startup 80/20 fallback; no unrecorded opponent substitution. Trace. |
| T3-TRAIN-005 | Publish a new opponent mid-episode; alter archived checkpoint bytes | Existing world retains its original opponent; tampering fails hash validation; future-world assignment explicit. Artifact/trace. |
| T3-TRAIN-006 | Different operator/worker completion order and seeded sampler streams | Reproducible declared trial ordering and provenance; no unintended RNG-stream collisions; concurrency differences qualified by profile. Trace. |
| T3-TRAIN-007 | IPPO and centralized counterpart on identical complete-world trajectories including deceased controllers | Identical Monte Carlo targets and actor/candidate representation; only allowed critic information differs. I/O/trace. |
| T3-TRAIN-008 | Event/decision/opponent/burn-in/epoch counters intentionally differ | Budget counts learning-faction decisions; all other quantities reported separately; no inflated sample claim. Trace/report. |

## TUNE: search, checkpoint selection and split isolation

Source: testing plan section 7; modeling proposal sections 8–9.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-TUNE-001 | Fixed-default no-search path and finite 2×2 grid; duplicate/unknown parameters | Exactly declared trials/seed replications; canonical IDs; invalid search rejected before allocation. Manifest/trace. |
| T3-TUNE-002 | Synthetic A/B/C ranking table, plus unequal-family-size aggregation fixture from the testing plan | Select B under both specified fixtures; changing test scores/completion order has no effect; frozen family weights respected. I/O/access trace. |
| T3-TUNE-003 | Earlier checkpoint has better validation than latest; exact ties | Use frozen checkpoint-selection rule and deterministic tie resolution, not training reward or filesystem order. Trace/artifact. |
| T3-TUNE-004 | Best cohort candidate violates individual-survival guard | Select an admissible candidate or report no winner; do not ignore guard to ensure selection. I/O/report. |
| T3-TUNE-005 | Trainer, normalizer, curriculum and archive request forbidden split information | Access fails before data is returned; rejected request recorded; changing unopened test data leaves selection unchanged. Access trace. |
| T3-TUNE-006 | Different seed/path labels hide same canonical layout/scenario content; published smoke test reused as “unseen” | Detect split overlap or label reuse honestly; no unseen-instance claim based solely on distinct integers. Manifest/report. |
| T3-TUNE-007 | Trial crashes, times out, gives NaN or misses a required seed; allowed infrastructure retry | Preserve all attempts/costs; incomplete candidate ineligible; no favorable-seed replacement. Trace/report. |
| T3-TUNE-008 | Budget exhausted before next launch; in-flight complete episodes exceed soft decision target | Stop launches, retain actual overshoot, obey hard resource stop with incomplete verdict if necessary. Counters/trace. |
| T3-TUNE-009 | Resume tuner at supported boundary | Same remaining trial schedule, incumbent and final selection; no duplicate completed trial or lost failed attempt. Artifact/trace. |
| T3-TUNE-010 | Change objective, validation set, baseline, analysis code or selected artifact after selection freeze | Invalidate/reissue selection identity; no old sealed-evaluation claim survives changed inputs. Artifact/report. |
| T3-TUNE-011 | Select baseline using validation; hidden-test ordering favors a different comparator | Baseline fixed or preregistered simultaneous set retained; no post-test comparator selection. Access/selection trace. |

## EVAL: evaluation procedure, statistics and capability verdicts

Source: modeling proposal section 9; testing plan section 8.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-EVAL-001 | Evaluation with optimizer/normalizer mutation traps and selected artifact digests | No optimizer step or actor/critic weight/normalizer mutation; simulator world and episode-private memory evolve normally; memory resets between episodes. I/O/artifact/trace. |
| T3-EVAL-002 | Human conversion followed by Zombie death; horizon survivor; incomplete run | Correct distinct identity/species/controller metrics and causes/censoring; failure never silently becomes survival. Math/report. |
| T3-EVAL-003 | Raw ledger with known populations, successful/failed cures, actual healing and rejected actions | Independent metric totals agree; full outcome components remain available, not only reward. Math/trace/report. |
| T3-EVAL-004 | Paired runs, missing/duplicate IDs and literal bootstrap indices for shared-scenario and independent-scenario designs | Preserve crossed/shared scenario blocks or nested independent draws as appropriate; correct quantiles/missing-data policy; no per-agent pseudoreplication. Math/report. |
| T3-EVAL-005 | Permute rows, duplicate agent records within one world, swap model labels | Order invariant aggregates; experimental sample count unchanged by agent duplication; paired difference reverses sign. Math/report. |
| T3-EVAL-006 | Boundary results around Delta C=.05, CI lower bound zero and survival decline=.05 | Separate practical effect, confidence and guard verdicts; equality rules explicit; no false capability pass. Math/report. |
| T3-EVAL-007 | Synthetic cyclic cross-play matrix; missing matchup | Preserve directed matchup IDs and outcomes; missing cell visible; no unsupported total ranking/dominance claim. Report. |
| T3-EVAL-008 | Failed episodes, multiple endpoints and attractive replay | Retain failures/seeds; preregistered multiplicity/primary labels; representative replay follows declared selection rule. Report/provenance. |
| T3-EVAL-009 | New seeds on old maps versus held-out layouts; fixed-density scale versus crowding | Correct generalization labels; separate population and density conditions; no unsupported distribution claims. Manifest/report. |
| T3-EVAL-010 | Alter a raw result, normalizer, metric definition or analysis code after report generation | Provenance invalidates cached conclusions; reanalysis produces a new record. Artifact/report. |

## EMERGE: grouping and functional-cooperation analysis

Source: modeling proposal section 9.4; testing plan section 8.3.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-EMERGE-001 | Three connected members at samples 0 through 10 s; 9 s variant; exactly 10 m distance | Duration 10 s, not 11; threshold/size inclusivity correct; short variant rejected as persistent. Math/report. |
| T3-EMERGE-002 | Chain component, membership split/merge, death, conversion and re-entry | Correct components, Jaccard tracking/ties and lifespan; no duplicated lifetime or retained wrong-species membership. Report. |
| T3-EMERGE-003 | Known role composition including absent role; local role availability changes | Hand-calculated entropy and conditional comparison; descriptive relabeling not confused with physical-role intervention. Math/report. |
| T3-EMERGE-004 | Successful treatment/first aid/transfer/rally versus failed or cancelled attempts | Correct causal action/outcome linkage; cure not counted as healing; no benefit for attempts alone. Trace/report. |
| T3-EMERGE-005 | Stockpile clustering without helpful interactions; null retaining density/resource attraction | Proximity reported separately; no automatic functional-cooperation conclusion; null constraints verified. Report. |
| T3-EMERGE-006 | Signal ablation from episode start with remembered report-navigation opportunity | Remove live/cached/candidate signal information while preserving raw engine ledger; bypass mutant rejected. Trace/I/O. |
| T3-EMERGE-007 | GRU-only, cache-only and combined memory ablations; cross-seed partner shuffle | Intervention scope accurate and versioned; unablated information not claimed removed. Trace/report. |
| T3-EMERGE-008 | Unsupported/inconclusive hypothesis with valid pipeline; sensitivity grid missing cells | Correct scientific verdict without software-test failure for absent emergence; missing required analysis is a procedural failure. Report. |

## ARTIFACT: persistence, provenance and recovery

Source: modeling proposal sections 8.4 and 12; testing plan section 9.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-ARTIFACT-001 | Save/load actor through ordinary registry and simulation checkpoint, not just tensor loader | Full manifest/memory/source pin contract works; no hidden critic dependency. Artifact/real run trace. |
| T3-ARTIFACT-002 | Tamper weights, normalizer, encoder cap, dependencies, species metadata or a required shard | Reject incompatible artifact; no silent fallback reported as learned-model success. Artifact/I/O. |
| T3-ARTIFACT-003 | Simulation checkpoints before/after conversion and during actions; uninterrupted reference | Same qualified CPU continuation, RNG/state/memory/event semantics; no Human-memory inheritance. Trace/artifact. |
| T3-ARTIFACT-004 | Training save/restore at completed update versus uninterrupted reference | Actors/critics, optimizers, normalization, RNGs, counters, curriculum/league and offsets restored; same subsequent schedule/results. Artifact/trace. |
| T3-ARTIFACT-005 | Interrupt partial collection under minimum resume profile | Clearly incomplete segment; recover last supported checkpoint; abandoned rows not optimized; both attempts/cost retained. Artifact/report. |
| T3-ARTIFACT-006 | Optional full mid-collection resume with busy actors, team histories and unfinished shards | Qualify only if advertised: exact pending world/controller/faction/shard continuation; no duplicate rewards or updates. Trace/artifact. |
| T3-ARTIFACT-007 | Crash before/after atomic publication and corrupt a partial write | Restore a valid committed bundle or fail explicitly; never combine files from different generations. Artifact/process. |
| T3-ARTIFACT-008 | Separate variants: legacy PPO manifest reproducer, supported same-build continuation, changed-build runtime-v2 artifact | Legacy reproducer is diagnostic/unqualified if repair is outside scope, not a compatibility PASS. Supported continuation must succeed; incompatible build must reject. I/O/artifact. |

## SERVE: normal simulator and user interfaces

Source: modeling proposal section 12; existing model/architecture contracts.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-SERVE-001 | Human/Zombie defaults, per-agent override and conversion assignment | Correct registered artifact/species/version selected; friendly metadata accurate. I/O/trace. |
| T3-SERVE-002 | Fresh worker process without incidental parent registrations | Explicit plugin startup registration works; missing artifact/dependency gives actionable failure. Process/trace. |
| T3-SERVE-003 | CLI/API and GUI model selections on a small real run | Saved/reopened configuration preserves assignments; ordinary engine executes them; UI validation shows genuine failures. I/O/browser evidence. |
| T3-SERVE-004 | Optional artifact-grouped batch inference, policy exception and preparation cancellation | Frozen observations/per-agent RNG/memory isolation; no partial publication; existing fallback/cancellation contracts preserved. Trace/process. |
| T3-SERVE-005 | New models absent; rerun legacy default-model and extension/restart contracts | Existing behavior remains qualified under preserved tests; new implementation cannot redefine legacy expectations. Regression report. |

## RESOURCE: bounded execution and retained history

Source: modeling proposal section 10; testing plan section 9.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-RESOURCE-001 | CPU preflight with missing PyTorch; optional GPU explicitly selected without availability | Correct nonpassing readiness result; no silent skip or success attributed to historical training. Environment/process. |
| T3-RESOURCE-002 | Increase total recorded decisions with fixed active buffer/worker limits | Bounded resident buffers and audited memory counters; retained disk rows/events complete; no silent history sampling. Resource/ledger trace. |
| T3-RESOURCE-003 | Inject low-space and ENOSPC at storage boundaries; quota forecast below reserve | Do not launch an unaffordable job; clean failure/recovery and retained committed evidence; do not fill the real disk. Trace/process. |
| T3-RESOURCE-004 | Compare 1/2/4 environment workers and nested-pool settings | Report controlled decisions/s, wall/simulated time, learner cost and bytes correctly; detect oversubscription/miscounting. Profile report. |
| T3-RESOURCE-005 | Tiny reference and separately budgeted 128/256/1,000-agent runs | Scope and scale explicit; short prefix never labeled full baseline; no hardware-independent speed claim. Profile/report/artifact. |

## HARNESS: trustworthiness of the suite

Source: testing plan sections 3 and 10; existing adapter and harness principles.

| ID | Fixture or manipulation | Required result / retained evidence |
| --- | --- | --- |
| T3-HARNESS-001 | Duplicate IDs, unknown requirements, missing assertions, source drift and empty filters | Audit/selection error; no empty-suite pass; no automatic source refresh. I/O/report. |
| T3-HARNESS-002 | Missing parent arrays, vacuous wildcards, NaN, Boolean numeric values and malformed artifact references | Independent assertions/schema reject bad evidence. Math/I/O. |
| T3-HARNESS-003 | No adapter, malformed/unimportable factory, connected missing operation, runner fake as product | Absent/unloadable adapter gives `NOT_RUN`/exit 2 with startup error retained; loaded unsupported execution gives nonpassing exit 1; fake rejected. Process/report. |
| T3-HARNESS-004 | Timeout, child exception, worker leak, cleanup exception and pass-flag-only response | Nonpassing status, process containment and retained diagnostics. Process/I/O. |
| T3-HARNESS-005 | Mutate each named defect in testing-plan section 10 and the mathematical/lifecycle fixtures | At least one mapped oracle rejects each mutant; report individual detection and gaps, not only aggregate percentage. Mutation report. |
| T3-HARNESS-006 | Inspect child request; trap production imports from oracle modules | Expected answers withheld; oracle boundary respected; integration still calls the real engine. Trace/import audit. |
| T3-HARNESS-007 | Remove raw evidence file, corrupt hash, reuse output directory or leave uncommitted prefix | Evidence integrity fails; no overwritten run or dangling success link; partial artifacts labeled. Artifact/report. |
| T3-HARNESS-008 | Partial CPU success with absent scientific/full-scale gates | Report exact selected scope and omitted gates; no full product/research qualification claim. Report. |

## Variant expansion and completion rules

For action families, enumerate applicable legal/illegal variants across all 29 names, not just one Human and one Zombie example. For lifecycle families include Human healthy/infected/dead, Zombie active/dead, all eight roles, and conversion from specialized humans to role-free zombies. For persistence exercise memory and SQLite backends where supported by the existing framework, and serialize worker counts only within the qualified determinism profile.

Exercise candidate/observation caps at zero, one, exact cap and overflow, with no-tie and explicitly documented tie cases. Test masks at legal range/cost/cooldown boundaries, while avoiding impossible fixtures that accidentally test initialization rather than the intended rule. Statistical tests have independently supplied synthetic data; real learning capability cases use the separately frozen study manifest and budgets.

Any optional capability must be declared before selecting a profile. A selected unsupported capability is nonpassing; an unselected optional capability is visibly unqualified. Case-family expansion, linked oracle derivations and requirement coverage are deliverables of suite authoring after review. This matrix alone does not establish a passing test suite.
