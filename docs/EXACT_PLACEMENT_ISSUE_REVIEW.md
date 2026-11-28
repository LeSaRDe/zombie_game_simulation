# I32 — Exact placement passes validation, then fails at launch

**Status: I32 and this plan were approved and implemented on 2026-11-28.** See the [implementation and verification report](EXACT_PLACEMENT_FIXES.md) for the completed behavior, evidence and remaining exact-sampling limits. This addresses the current step in [the task plan](../prompts/zombie_game_plans.md). The original proposal is preserved in [the pre-implementation snapshot](../artifacts/issue32-fix/preservation/sources/docs/EXACT_PLACEMENT_ISSUE_REVIEW.md). Ontology definitions, existing test assertions and historical run records are retained.

The proposed fix makes GUI validation establish initialization readiness for the selected configuration and seed, and makes launch use that prepared initial state. It also explains when exact sampling cannot find a state within its budget. It does **not** promise that every feasible dense scenario can be sampled exactly in a practical time.

## What happened in your run

The retained failed run has **20 humans and 20 zombies in a 20 × 20 m world**, seed **42**, the resized baseline geometry, a **2 m** minimum separation and **15 m** Human–Zombie separation. It requested exact sampling with **10,000 whole-configuration attempts**. Those distances correctly remained unchanged when the layout was resized. The [captured configuration](../artifacts/issue32-review/user-config/ecf295485c124a2c8a17a5ac0a215118.json) was obtained through a read-only connection to the existing workspace catalog.

| Finding | Evidence and consequence |
| --- | --- |
| Validate does not try to initialize the world | `ConfigurationHTTPController.validate()` only resolves/checks configuration fields. It returns `valid: true`. The GUI displays “Valid configuration”, although connectivity and sampled placement have not been checked. |
| Launch bypasses preparation | `ConfigurationEditor` validates fields again, creates a run with `start: true`, closes the editor and waits for a start receipt. Placement happens later inside the run worker. |
| The reported exhaustion is reproducible | The actual configuration passes field validation and the existing initializer exhausts its 10,000 attempts in approximately **1.79 s**. [Sampler reproduction](../artifacts/issue32-review/placement/actual_user40_20m_seed42.json). |
| A feasible arrangement exists | An independent Decimal-based checker verifies a constructed arrangement of all 40 agents, all 780 pair distances, all barriers and initial Zombie shelter exclusions. Minimum distance is **2.1 m**, and minimum cross-type distance is **15.4 m**. There is also room to perturb every position slightly. [Feasibility witness](../artifacts/issue32-review/ontology/feasibility_witness.json). |
| Exact rejection is nevertheless extremely unlikely to succeed | A conservative analytical bound puts the probability of success within 10,000 independent whole-configuration attempts at **at most 7.05 × 10⁻¹⁰**, under the ideal uniform sampling model. This is an upper bound, not a measured success rate or an infeasibility claim. For the actual fixed seed the outcome is deterministic. [Derivation and values](../artifacts/issue32-review/placement/actual_user40_probability_bound.json). |
| A successful preview is not retained for launch | Preview returns a display UUID, but launch never supplies it and independently samples again. This misses the implementation plan's prepared-preview reuse requirement. Deterministic regeneration with unchanged inputs is not itself evidence of a different distribution. |
| Preparation and startup errors have related lifecycle gaps | Preview does not use the existing disconnect-cancellable HTTP reader path; disposing the editor cancels metadata loading only. A failed initialization is recorded on the run, but its pending start receipt can report only “The run worker stopped before this command could be applied.” These paths need consistent cancellation and failure details. |

Source locations: [configuration and sampler](../src/zombie_sim/config.py), [HTTP controllers](../src/zombie_sim/server.py), [GUI controller](../gui/src/core/ConfigurationEditor.ts), [preview reader](../src/zombie_sim/read_tasks.py), [run worker and manager](../src/zombie_sim/application.py).

The actual captured configuration was also exercised against a fresh, isolated HTTP service using the unmodified production GUI controller. Five diagnostic checks passed, including the misleading validation/late failure, generic start-receipt error, preview error classification and missing preview cancellation. Preview currently classifies exhaustion as `INVALID_DOMAIN` and uses the complete error sentence as a field path. [Controller/API evidence](../artifacts/issue32-review/gui/controller-api.json) and [GUI review](../artifacts/issue32-review/gui/REVIEW.md). This is not a rendered-browser test; real Chromium/Firefox verification is part of the implementation plan below. The initial diagnostic assertion that expected the detailed error in the start receipt is [retained separately](../artifacts/issue32-review/gui/first-start-generic-error.json); correcting that harness assumption exposed the additional diagnostic-loss defect. Owned services and reader/worker resources were [cleanly released](../artifacts/issue32-review/gui/service-cleanup.json).

The inherited baseline configuration contains `allow_approximate: true` and its historical D5 approval, even though the selected sampler is `exact`. Inspection and reproduction confirm that **exact still means exact**: this flag did not cause a fallback. The interface should clearly distinguish the active sampler from inherited metadata and must not treat the old baseline approval as permission to silently replace this exact request.

### Why increasing the budget is not the main fix

Exact rejection samples independent positions, discards the entire candidate as soon as a constraint fails, and accepts only a fully legal configuration. This preserves the required conditional distribution. Dense mixed populations make legal candidates exceptionally rare.

For this square, two independent unrestricted positions have probability at most about 0.199652 of being at least 15 m apart. Correcting conservatively for the legal static areas gives at most about 0.219990. Every valid 40-agent configuration must satisfy 20 independent, disjoint Human–Zombie pairs, even before its other constraints are considered. Raising this bound to the twentieth power and multiplying by 10,000 gives the bound above. The [reproducible calculation](../artifacts/issue32-review/placement/probability_bound.py) uses exact rectangle-union areas and a conservative bound on π.

Repeating the same seed, parameters and budget repeats the same failure. A modestly larger budget or an arbitrary new seed is not a credible promised remedy here. A legal hand-built arrangement proves feasibility, but substituting it for the exact random sample would change the experiment.

As a **separate diagnostic**, scaling the complete layout to **200 × 200 m**, with the same counts, roles, seed, distances and exact budget, succeeded after **1,463 attempts**. This is a tested recovery example, not a change made to your run, a minimum required dimension, or a guarantee for other seeds. [Result](../artifacts/issue32-review/placement/actual_user40_scaled200m_diagnostic_only.json) and [declared differences](../artifacts/issue32-review/placement/actual_user40_scaled200m_notes.json).

## Ontology decision

**No ontology redefinition or reformalization is required.** The review read all 44 canonical sources: Markdown, the core/catalog Turtle and RDF/XML ontology serialization, SHACL, the baseline and all 38 examples, together with coverage and provenance documentation. The read receipt records source hashes, RDF/SPARQL parsing, RDF/XML equivalence and coverage-quotation checks. These checks are an ontology review, not a new claim that the entire formal-validation suite was rerun. [Source receipt](../artifacts/issue32-review/ontology/read_receipt.json).

Ontology §§15.5–15.6 require the existing geometry, separation, placement and revalidation semantics. Sections 2 and 16 distinguish a scenario definition from a realized run and require truthful initialization provenance. The formal coverage explicitly leaves sampling and executable feasibility to implementation checks. The approved implementation plan's D5 permits a separately disclosed approximation; it does not authorize silently approximating a request for exact placement. Implementation plan §§13.3–13.4 already require valid initialization before GUI start and fingerprint/seed-bound preview reuse.

The fix preserves agent counts, role/infection allocation, resources, distances, geometry, seeded random streams and the existing exact/approximate distribution contracts. There is no need to replace the ontology-derived test suite. Add regression coverage for the implementation gap while retaining its existing assertions and audit history.

## Proposed implementation

### 1. Give initialization one explicit preparation owner

Add an object-oriented `InitializationPreparationService` with typed `PreparationResult`, `PlacementDiagnostics` and `PreparedInitialization` records. Use `ConfigurationService` for the existing resolution, connectivity, allocation, placement and final validation rules. Preparation runs in the existing isolated, bounded reader infrastructure; it creates no simulation run, writer lease or decision execution.

Distinguish **configuration checked**, **preparing**, **ready**, **budget exhausted**, **invalid geometry/configuration**, and **cancelled**. Return structured diagnostic fields for sampler/version, seed, counts, world dimensions, separation distances and consumed/configured budgets. Preserve `PlacementError` compatibility for headless callers. Exhaustion must say that no sample was found within the budget; it must not assert infeasibility.

Keep the lightweight configuration API compatible, but explicitly identify its limited validation scope and unchecked initialization status. Use a preparation endpoint for GUI readiness. CLI `validate --preview` continues to perform full initialization checks and receives the same useful placement diagnostics; ordinary CLI validation remains clearly documented as configuration checking.

### 2. Make Validate, Preview and Launch share that preparation

The existing GUI **Validate** action will check initialization as well as fields. Show “Checking configuration”, “Preparing placement”, and then either **“Ready to launch with seed 42”** or a specific inline failure. Preview uses the same prepared state and adds the world view. Launch automatically performs preparation when no current prepared result exists, so the user does not have to discover an optional prerequisite button.

On placement failure, keep the editor, all draft fields and diagnostics visible. Do not create a failed simulation entry for a preparation failure. Provide ordinary controls for world dimensions, population and exact attempt budget, with clear units and the distinction between whole-configuration and per-point attempts. Offer the approximate sampler as an explicit user choice with its existing opt-in requirements; explain that it can also fail and does not guarantee uniform mixing. No automatic resizing, population reduction, seed retry or sampler substitution.

Any configuration edit, import, preset change, seed change or relevant version change invalidates readiness. The interface must not show a stale ready state while edited numeric/JSON fields are unfinished. Each replicate seed requires its own preparation; preflight all selected seeds before submitting the batch, reporting which seed failed. A later unrelated create failure must accurately report already-created runs and their existing receipts.

### 3. Retain and verify the exact prepared initial state

Add a workspace-owned `PreparedInitializationRepository` behind an injectable port. Store immutable server-generated artifacts with the complete initial semantic state, resolved configuration fingerprint, seed, sampler/version, source/build bindings, checksum and preparation diagnostics. Return an opaque identifier to the GUI; do not accept browser-supplied world state as trusted preparation.

Use bounded retention: configurable limits with initial defaults of **32 unclaimed artifacts, 128 MiB total and 15 minutes idle lifetime**. A selected batch may pin up to its existing eight prepared inputs during admission. Expired or incompatible artifacts require visible regeneration before admission; they must not be silently trusted. Artifact creation is atomic, and cancellation removes incomplete results.

Extend managed creation to accept and validate a prepared artifact before reserving the run. Match the complete resolved configuration, seed, workspace, sampler and source/build bindings. Attach an immutable copy to the admitted run before launching its worker. The worker consumes this state through an explicit initialization collaborator and then performs ordinary runtime setup and initial-history publication, without rerunning the sampler or consuming additional simulation RNG draws. Preserve normal direct initialization and injected factory compatibility. Bind the actual initializer/provider identity as well: preserve custom initialization hooks, or explicitly reject unsupported preparation before admission instead of silently bypassing them.

The artifact contains initialization independent of run identity. Each independent create receives its own run ID and private runtime ownership; retries retain the already-admitted identity. Compare prepared/direct semantic states with only run identity and separately verified preparation-audit fields accounted for, and compare subsequent keyed random draws exactly.

The run's attached input remains durable even if the preview cache expires or the service restarts. Retry reconciliation must retain the same run identity and input; an acknowledged create is not repeated because the preview token has expired. Record artifact reuse in run provenance without rewriting the configuration or old histories. Keep historical restore/continuation paths separate from new-run preparation.

### 4. Complete cancellation and failure reporting

Route preparation through `HTTPReadController` and its existing reader cancellation. Give the editor an owned preparation request/generation: cancel on close, replacement, explicit cancellation or disposal; ignore stale results. Make service shutdown drain or cancel preparation through existing ownership rules, with bounded reader/file cleanup. Cancellation before admission cannot create a run; once a create is admitted, reconcile its command receipt instead of pretending a browser abort undoes it.

For direct API/CLI creation and other startup failures, carry the recorded root initialization diagnostic into the relevant failure response and rejected pending start receipt. Preserve generation, idempotency, command ordering and audit records. A concise user-facing reason and detailed diagnostic record should describe the same failure.

### 5. Documentation and preservation

Update the GUI/startup guide, configuration/API documentation and class/flow diagrams to explain preparation, exact versus approximate sampling, retained inputs, cancellation and the limits of readiness. Readiness certifies the selected initial state; it cannot guarantee that later model loading, disk I/O or simulation execution will never fail.

Archive current provenance manifests/reports before refreshing plan-source metadata after approval, then rerun formal validation. Leave normative ontology files, existing test assertions and all old run/checkpoint/audit artifacts intact. Keep new evidence under a separate I32 implementation directory.

## Verification required before calling this fixed

| Area | Required evidence |
| --- | --- |
| Reported 20 × 20 m configuration | GUI Validate and direct Launch both expose exact exhaustion in the editor; draft remains intact; no simulation run/worker is created; no fallback or constraint change; error does not claim infeasibility. Preserve the positive-volume feasibility witness as a counterexample to false infeasibility claims. |
| Successful exact initialization | Small preset and the diagnostic 200 × 200 m layout validate, preview and launch; independent checks confirm every count, distance, barrier and shelter constraint. Prepared and directly initialized states/random streams match for identical inputs. Prove sampler is not invoked a second time on reuse. |
| Approximate and explicit inputs | Retain D5 opt-in and sampler diagnostics; test approved baseline preparation, user-selected relocation, explicit coordinates and imported states through their appropriate distinct contracts. No claimed exact uniformity for relocation or hand-built inputs. |
| Artifact validity and ownership | Seed/configuration/edit invalidation, modified/tampered/missing/expired/cross-workspace/version-mismatched inputs, bounded eviction, restart, duplicate create, admission/cancellation races and worker recovery. Existing run/checkpoint/audit files remain unchanged. |
| Real GUI workflows | Chromium and Firefox: Validate→Launch, Preview→Launch, direct Launch, editing after success/failure, failed seed in a batch, lost response and receipt reconciliation, narrow layouts, slow preparation, close/cancel/reopen and service shutdown. Capture rendered behavior as well as controller/API assertions. |
| Regression and formal checks | Run existing initialization, placement, configuration, GUI RNG isolation, creation/idempotency, interruption, restoration, geometry and audit acceptance cases; architecture/type checks, GUI build and all supplied browser cases; formal validation with archived provenance. Run 1,000-agent initialization/preview/start/clean-stop checks without replacing the already qualified full-duration baseline evidence. If runtime evolution code changes, expand verification to affected simulation/differential suites and report the actual scope. |

Success means a placement failure is discovered before GUI run admission, and a successful preparation is the state actually launched. Exact sampling remains honest and bounded. Making this particular 20 × 20 m scenario routinely start would require an additional justified exact-sampling algorithm or an explicitly chosen change to the experiment; this proposal does not disguise either as an error-handling fix.

## Approval record

The owner approved **I32 and the implementation plan above** on 2026-11-28: “I approve I32 and the proposed implementation plan. Implement and rigorously verify the fixes, preserving the ontology and existing audit history, and update the documentation and class diagrams.” The required review-and-approval step is complete.
