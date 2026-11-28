# Post-refactor GUI responsiveness review: I28–I31

**Status: I28–I31 and this implementation plan were approved on 2026-11-28. Implementation and verification are complete: all 12 release gates and all 544 acceptance cases pass, including the original full baseline.** See the [implementation and verification report](RESPONSIVENESS_FIXES.md). The original proposal and diagnosis are preserved under `artifacts/issues28-31-fix/preservation` and `artifacts/current-issues-review`.

This review addresses the current step in [the task plan](../prompts/zombie_game_plans.md): unreliable-looking termination, slow world updates for a 100 × 100 world containing 100 humans and 100 zombies, and a careful search for related defects. The plan requires causes, proposed solutions and justification before approval. The earlier P1–P7 implementation and I01–I27 evidence remain historical records; their passing tests do not qualify these newly reproduced workflows.

## Findings at a glance

| ID | Finding | Concrete evidence | Proposed result |
| --- | --- | --- | --- |
| I28 | Termination waits behind a long decision computation | With the exact copied user configuration, an ordinary terminate request took **10.044 s** to apply and **10.354 s** for worker cleanup. | Check terminal requests during discardable preparation; publish termination at a safe committed boundary and report cleanup separately. |
| I29 | The dense scenario computes much more slowly after the refactor; historical scene reads also grow unnecessarily | Reaching simulation time 5 took **114.94 s** after refactoring versus **65.31 s** with the preserved implementation: **1.76× slower**. Sampled worlds/events matched. Profiling identifies routing/geometry as the largest cost. | Optimize repeated routing/geometry checks, typed-record conversion and copying while preserving OOP ownership; read and project only records needed by the existing scene contract. |
| I30 | An acknowledged command keeps execution controls locked while a display read loads | Real Chromium: Pause was applied, but a held view response kept Terminate disabled for **2,539 ms**. No terminate request was admitted until the read finished. | Finish command-pending state at its receipt; let display loading have an independent lifecycle. |
| I31 | Slow history reads can prevent replay from displaying any new frame | Real Chromium with a **900 ms** response delay: **eight requests in 4.3 s**, no new displayed frame while playing; the frame appeared after pausing playback. | Allow one playback read at a time and coalesce the next desired cursor instead of repeatedly cancelling useful work. |

These are different mechanisms. Slow simulation time advancement, slow frame delivery, a disabled command button and a pending termination receipt must be measured and reported separately.

## Ontology and preservation decision

**No ontology redefinition or new game rule is required.** The review covers the Markdown specification, core/catalog Turtle, OWL/XML, SHACL, baseline instance, all 38 formal example fixtures, and package coverage/provenance. Five RDF graphs and 70 SPARQL queries parsed; OWL/XML matches the core/catalog graph. This was a source/consistency review, not a fresh full formal-validation pass. See the [ontology review](../artifacts/current-issues-review/ontology/REVIEW.md) and [source receipt](../artifacts/current-issues-review/ontology/source-review.json).

Ontology §§14.1–14.3 and 16.1 leave physical scheduling, storage and visualization to the implementation. They still require a valid semantic order and complete reconstructable history. Section 15.6 permits the requested dimensions and populations, subject to the same placement and geometry rules.

The fixes must preserve:

- Agent identities, exact time/revision, local sensing and occlusion, all 29 action contracts, same-time arbitration, biological precedence, model input/output semantics and recorded random outcomes.
- Atomic world/runtime/event/receipt publication and the distinction between pending, acknowledged and cleaned-up termination. No partial simultaneous decision batch may become a committed game state.
- Existing committed history, checkpoints, terminal replay, exact model-memory ownership, and public SDK behavior. “Without save” continues to mean no **new requested checkpoint**, not deletion of previously committed data.
- OOP boundaries: typed immutable world ownership, isolated planning, storage ports, and functional React views with behavior owned by controllers.

The updated task plan has a new hash. After approval, archive existing provenance and validation reports, refresh only their plan-source references, and rerun formal validation. Do not alter normative ontology or old audit evidence to make provenance checks pass.

## I28 — Termination responsiveness

### Cause and limits of the evidence

The scheduler checks for control requests before and after a scheduled boundary. A same-time decision boundary can prepare observations, invoke many policies, wait for worker results, plan actions and commit before the next check. The dense scenario makes this interval visibly long. See [SchedulerService](../src/zombie_sim/core/scheduler.py), [DecisionService](../src/zombie_sim/core/decisions.py), [ParallelExecutionService](../src/zombie_sim/core/parallel_service.py) and [ScheduledBoundary](../src/zombie_sim/execution/scheduled_boundary.py).

The real reproduction submitted terminate approximately 0.3 s after start. The public frontier remained at time 0/revision 0 while the request was pending; the ongoing decision boundary committed revision 1, then termination applied. The worker exited normally, leases were empty, the existing checkpoint was unchanged, and the final boundary stayed fixed. [Run evidence](../artifacts/current-issues-review/termination/reproduction.json).

Read-only inspection of the matching existing user run finds an applied termination at time 8/revision 723 and a matching final ledger. This proves eventual termination in that retained record; it does not establish the original click's latency or browser state. I have not reproduced continued semantic execution **after** an applied termination receipt. The matching run's configured checkpoint cadence was 300 seconds/250,000 transactions, so ordinary periodic checkpointing cannot explain its early slowdown. [Investigation](../artifacts/current-issues-review/termination/FINDINGS.md).

### Proposed implementation

1. Introduce an explicit control probe for terminal requests, separate from the existing ordinary boundary-yield check. Only cancel preparation when the next FIFO control is terminate and its generation/revision guards are admissible at the saved committed boundary. A stale request or a terminate queued behind an earlier control must not cause speculative cancellation. Check the eligible probe at bounded intervals during default observation/task preparation, between model calls, while waiting for detached worker results, and immediately before planning/publication. Avoid a database query at every geometry operation.
2. Represent a requested preparation yield as a dedicated control outcome. Restore the uncommitted `ScheduledBoundary`: queue, due-decision set, exact clock, private memories, random continuation and preparation caches. Do not classify this as storage failure or synthesize a fallback wait action.
3. Discard all partial inference/planning results and acknowledge termination against the last completely committed boundary. Never split the same-time decision batch. Once an atomic commit starts, complete or reconcile it before acknowledging termination.
4. Keep rule planning isolated from the control database. The execution owner probes before planning and after a plan is ready; planning itself receives no repository, publisher or manager capability.
5. Make detached workers stop between controller calls where possible. Track outstanding compute work through cleanup and ignore late results after cancellation. Do not kill the authoritative journal writer or claim cleanup finished while owned workers remain alive.
6. Expose the actual phase in control status: preparing decisions, waiting for a model, publishing a boundary/checkpoint, termination acknowledged, or cleaning up. Keep the original command identity available for receipt reconciliation and distinguish an unavailable response from a rejected command.

**Boundary of this proposal:** preserve the existing `decide(observation, memory, rng)` SDK and injected service signatures. An arbitrary custom model already executing inline Python/native code cannot be safely interrupted at an arbitrary instruction. Such a call may still delay termination; report that state honestly. Ordinary pause/resume should retain boundary-yield behavior until equivalence is established, because discarding and reinvoking nondeterministic custom models can change a later run. An already-started checkpoint publication should finish its safe publication protocol before termination; do not interrupt fsync/envelope/promotion. None of these limitations justifies the measured avoidable delay in default preparation. The [cancellation design review](../artifacts/current-issues-review/termination/CANCELLATION_REVIEW.md) specifies the checks and limitations in more detail.

### Why this resolves the defect

Preparation has no publishing capability. Discarding it and restoring its owner can shorten the wait without inventing a partial game state. The receipt still identifies a durable state; resource cleanup has a separate truthfully reported endpoint. I29 removes the large avoidable preparation cost, while this change makes terminal requests observable during the remaining work.

### Required verification

Reproduce termination during the first and later dense decision batches, task construction, worker waits, planning and checkpoint publication. Verify unchanged pre-request history, exactly one terminal receipt, no new checkpoint caused by terminate, fixed post-receipt revision/time and actual worker/lease cleanup. Exercise one and multiple workers, controlled slow models, late results, stale/revision-guarded termination, earlier queued controls, storage failure and uncertain-commit reconciliation. Compare every restored continuation field at a cancelled boundary; ordinary no-control runs and supported pause/resume continuations must retain their original semantic results. Measure admission, applied receipt and cleanup separately; require a demonstrated reduction from the default-model 10-second reproduction, while retaining the documented custom-model and in-progress-publication limits.

## I29 — Simulation and world-view performance

### Measurements and cause

The decisive comparison uses the exact resolved configuration copied from the reported 100 × 100, 100-human/100-zombie run with automatic selection of 23 workers. Both packages produced 386 revisions, 521 decisions and 2,151 events through simulation time 5. World and event hashes matched at times 0, 1, 2 and 5 after removing only the two already-reviewed provenance metadata differences. [Paired results](../artifacts/current-issues-review/performance/user-comparison.json).

The [performance investigation](../artifacts/current-issues-review/performance/REPORT.md) records the scenario, reproduction commands, individual timing segments, profile attribution and focused geometry/read-model verification requirements.

| Measurement | Preserved implementation | Current implementation |
| --- | ---: | ---: |
| Total measured advancement through time 5 | 65.31 s | 114.94 s |
| Scene history read + projection + bundle/JSON at time 5 | 0.151 s | 0.157 s |

These are sequential runs on a shared host, not isolated benchmark claims. They demonstrate an early engine regression with equivalent results; they do not establish that canvas painting is slower. Existing rendering tests predominantly pause the benchmark run before measuring frames and interactions, so a rendering pass did not cover this live-progression defect.

The [complete coordinator profile](../artifacts/current-issues-review/performance/user-current-profile-auto/advance-profile.txt) identifies routing as the largest cost. It recorded 2,080 route calls, 1,780,924 segment-clear checks and 43,642,753 rectangle intersection checks. The refactor changed the geometry helpers from ordinary dictionary checks to abstract `Mapping` checks, including inside these very frequent point/rectangle conversions. The profile recorded 186,034,606 abstract-class instance checks.

| Profiled work | Calls | Cumulative seconds |
| --- | ---: | ---: |
| Geometry routing | 2,080 | 306.73 |
| Abstract-class instance checks | 186,034,606 | 46.43 |
| Immutable runtime-value freezing | 23,920 total / 22,486 primitive | 30.50 |
| Typed entity → record encoding | 497,245 | 14.37 |
| Read-only record lookup/encoding | 147,748 | 11.73 |

These profile times overlap and must not be added. Profiling increased wall time to approximately 432 s; that is **not** the unprofiled regression measurement. The profile used one advance-to-5 call, while the paired timings sampled 0/1/2/5 and therefore recorded three additional explicit clock-boundary commits. This is a measurement setup difference, not a claimed semantic mismatch. Worker CPU is not comprehensively attributed by the coordinator profile.

Routing was already expensive in the preserved implementation; the frequent generalized geometry dispatch adds cost to that path. The typed/dictionary boundary also adds repeated work: `_RecordCollection` serializes complete entities for repeated reads, including membership tests through its inherited mapping implementation; observations request these records repeatedly; worker chunks reconstruct typed worlds from detached neighborhood records and then convert them again. Prioritize geometry first, then measured conversion/freezing costs, rather than treating all OOP abstraction as inherently slow.

A bounded comparison loaded the unchanged preserved/current geometry modules with identical captured inputs and alternated their measurement order over three repetitions. Six obstructed routes produced exactly the same ordered waypoints, but took median **1.196 s / 1.662 s** (preserved/current), a **1.39×** regression. Corresponding collision checks were **1.45×** slower with identical results. A separate direct-route sample showed **1.44×** route and **1.47×** collision cost. These small shared-host measurements isolate the geometry change; they do not attribute the entire engine slowdown to it. [Obstructed-route evidence](../artifacts/current-issues-review/performance/geometry-hard-comparison.json); [direct-route evidence](../artifacts/current-issues-review/performance/geometry-comparison.json). The coordinator profile separately records 18,243 observation-task membership checks that trigger entity serialization, taking 2.243 s within the record-lookup total above.

There is also an older scene-reading cost that grows with retained history. `History.state_at()` reconstructs full intent/occurrence collections, then projection and snapshot materialization copy them before `view_bundle` removes records the GUI never receives. In a separate simplified 200-agent dense control, time 40/revision 4,254 contained 3,147 occurrences: read 0.282 s, projection 0.372 s, bundle/JSON 0.007 s. This **0.661 s** excludes reader-process transport and final response copying. It also makes I31 relevant without an artificially slow network. This simplified control is not the paired exact user scenario.

### Proposed implementation

1. Optimize [geometry](../src/zombie_sim/geometry.py) first: normalize coordinates and blocking rectangles once per owned geometry input, add fast paths for ordinary tuples/lists/dictionaries with a compatible fallback for other supported mappings, and avoid millions of repeated abstract-class checks. Reuse static visibility-graph/collision work where equivalent. Preserve closed boundaries, tangent/endpoint contact, corner clearance, floating-point operation/tie behavior and route output order.
2. Keep authoritative state typed and immutable. Give internal observation computation a dated read model with direct typed access or bounded owned projection reuse. Add direct membership/key tests that do not serialize an entity. Convert to detached dictionaries at public/model/serialization boundaries, rather than repeatedly throughout an internal calculation. Preserve independent mutable return values at existing public compatibility APIs.
3. Reuse immutable geometry/profile data and exact-time positions only with correct dependency keys. Routing caches must key the agent's actual known barrier set and bounds, not a global map that exposes unseen geometry. Invalidate on clock, movement occurrence, barrier, role/profile or revision changes as required. Bound cache entries/memory; prove that older worlds and plugin-visible objects cannot be mutated through them.
4. Remove avoidable typed → dictionary → typed round trips in worker task preparation and repeated freezing of already-owned unchanged runtime values. Preserve worker isolation, public observation visibility, canonical result ordering, custom-memory types/aliasing, signed-zero/path representations and recorded policy inputs. Do not reduce sensing, skip agents, change decision frequency or alter routing/LOS semantics to improve a timing number.
5. Add a scene-oriented query/projection path behind the history port. Select the same bounded intent/occurrence subset already used by the scene contract before decoding/copying it, and avoid duplicate copies of an already private request-owned result. Retain required referenced actions and all other existing scene fields. Keep full semantic snapshots, exports, research queries and audit history complete.
6. Use exact run/revision/time/mode keys and bounded reader ownership for scene reuse. Ensure old ledgers and alternate history adapters have a validated equivalent path; retain cancellable reader cleanup and per-request result isolation. A faster scene must remain an exact projection of its recorded cursor.
7. Add live progression measurements alongside painting measurements: decision latency, committed revisions per second, simulated seconds per wall second, snapshot-stage duration, displayed frame age, view response size, and memory. Sample these independently of animation frame rate.

### Why this resolves the defect

The paired timings and matching states/events establish the regression. The profile and source comparison identify the specific routing, dispatch and representation work to address. Normalizing and reusing equivalent geometry and removing redundant conversions attack those costs while retaining the new ownership architecture. Filtering only records that the existing scene already omits prevents presentation work from repeatedly copying an ever-growing action history without dropping the history itself. Semantic equality and fresh unprofiled measurements must demonstrate the resulting improvement; the profile alone is not a promise of a particular speedup.

### Required verification and success criteria

- Retain the unmodified diagnosis and archived implementation. Run at least three paired short exact-scenario measurements under recorded comparable conditions. Target a median engine time no slower than the preserved implementation; report a remaining regression as unresolved instead of declaring success from a high canvas FPS.
- Cover 1/2/4 workers and the reported automatic configuration; separate cold process startup from warm steady execution. Measure GUI disconnected, live follow, and slow-reader conditions, plus short and aged histories.
- Compare exact observations, world records, event order/content, random outcomes and all durable continuation fields. Retain the existing strict scalar/codec, custom-memory, conversion, geometry, storage-crash and restore tests.
- Compare scene output with the existing full-history oracle at exact times/revisions, including interpolation, active actions, death/conversion, gate changes and terminal views. Bound cache/process counts and retained memory under repeated views/cancellation.
- Keep the existing rendering, pan/selection and transport acknowledgement budgets. A quick pending transport receipt is not a completed termination acknowledgement. Report both separately.

## I30 — Display reads block acknowledged execution controls

### Cause and evidence

[`ExecutionSession.execute`](../gui/src/core/ExecutionSession.ts) awaits `context.loadView()` and catalog refresh before its `finally` clears `pending`. [`Workspace`](../gui/src/views/Workspace.tsx) disables Terminate and other execution controls on that flag. A completed mutation therefore retains its command lock for an unrelated read.

Both the actual controller and the packaged Chromium GUI reproduced this. Pause was already acknowledged at generation 2. Holding the following HTTP view response kept Terminate disabled for 2,539 ms, and a native click admitted no command. After the response was released, a normal Terminate click applied and worker cleanup completed. [Browser evidence](../artifacts/current-issues-review/control-view/README.md) and [screenshot](../artifacts/current-issues-review/control-view/pause-applied-terminate-disabled.png).

### Proposed implementation and justification

Complete mutation-pending state as soon as the authoritative command receipt has been reconciled and its generation/status applied. Schedule view and catalog refresh through their independent cancellable reader lifecycles; their failures must not reclassify an applied command as failed or keep execution controls disabled. Keep genuine unknown/pending command outcomes serialized and retain the original receipt identity for reconciliation. Preserve run-switch guards and intentional stale-generation rejection with explicit refresh.

This removes the demonstrated dependency: a slow or failed display request can no longer block a new control command after the prior one is acknowledged.

**Tests:** actual Chromium and Firefox with held, failed and aborted post-ack view/catalog reads; terminate availability and exactly one admitted command; correct generations after retries; switching runs while the old read returns; no false success while a command remains genuinely pending. Preserve the existing stale second-client rejection/Refresh controls acceptance case.

## I31 — Replay starves when a read exceeds its timer interval

### Cause and evidence

[`Workspace`](../gui/src/views/Workspace.tsx) starts `loadView()` every 500 ms while playing. [`ViewSession.loadView`](../gui/src/core/ViewSession.ts) aborts its previous request and advances the request generation. A read slower than the interval is repeatedly superseded before it can update the scene.

The real packaged Chromium GUI issued eight requests during a 4.3-second observation with a 900 ms response delay. Its desired cursor advanced to time 1 while its displayed cursor stayed at time 0. Pausing allowed the last read to display time 1. The browser reported no page errors. [Reproduction](../artifacts/current-issues-review/replay/report.json) and [screenshot](../artifacts/current-issues-review/replay/playback-starved.png).

### Proposed implementation and justification

Give replay playback an owned controller with one read in flight. Track the latest desired playback cursor separately from the verified displayed cursor; after a read completes, request the coalesced next target. An ordinary playback timer must not abort its own useful read. Explicit user seeks, run/perspective changes, return to live and disposal must still invalidate obsolete responses immediately. **Pause stops new/coalesced playback requests but allows the current read to finish**, unless an explicit seek or context change invalidates it. Show the last verified cursor while another is loading. Keep exact times and recorded interpolation; never invoke model decisions to animate history.

A completed read will then be displayed even when it takes longer than 500 ms. Coalescing bounds the work without inventing uncommitted frames or allowing stale responses to overwrite an explicit seek.

**Tests:** real Chromium/Firefox playback at fast, 900 ms and multi-second response times; monotonic accepted playback frames, at most one in-flight playback read, bounded queued target, explicit seek/run/perspective cancellation, pause/resume, terminal frontier and repeated start/stop. Verify that playback adds no simulation commands, decisions, draws or ledger changes.

## Implementation order and final qualification after approval

1. Preserve this diagnosis, relevant source hashes, original test definitions and old qualification evidence. Add regression cases reproducing I28–I31 before their fixes.
2. Implement I30 and I31 with focused controller/browser verification.
3. Implement the measured I29 hot-path changes and safe scene projection; compare semantic results and performance incrementally.
4. Implement I28 terminal-aware preparation and truthful phase/cleanup reporting; prove rollback and commit-reconciliation behavior on both persistence backends.
5. Run the existing acceptance/architecture/differential suites and the new regressions. Include actual Chromium/Firefox workflows, installed-package/SDK continuation, formal/provenance checks, observer-isolation checks, and the full baseline required by release qualification. Store fresh reports under a new issue-fix directory; do not overwrite the prior P1–P7 qualification.
6. Regenerate affected class/architecture diagrams and ontology-to-code mappings, update the GUI/user/migration documentation, and report each issue's measured before/after result and any remaining limitation.

The broader review also checked stale-control behavior, command receipts, worker cleanup, observer isolation, reader cancellation, stream backpressure and existing verification coverage. Stale second-client rejection is intentional; the existing explicit **Refresh controls** action works and is not proposed as a defect. Unproven leads are not presented as confirmed failures. No review can establish the absence of every future defect; the concrete new regressions above define the work to qualify.

**Approval received:** “I approve I28–I31 and the proposed implementation plan. Implement and rigorously verify the fixes, preserving the ontology and existing audit history, and update the documentation.” The diagnosis above records the pre-fix behavior; fresh implementation evidence is retained separately under `artifacts/issues28-31-fix`.
