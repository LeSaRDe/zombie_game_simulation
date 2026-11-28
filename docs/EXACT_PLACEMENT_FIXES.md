# I32 — Initialization readiness and prepared launch

I32 was approved on 2026-11-28. GUI **Validate**, **Preview placement** and
**Launch run** now establish actual initialization readiness for the selected
configuration and seed. Launch consumes the verified initial state. A placement
failure stays in the editor before a run is created, with the original cause and
useful sampler diagnostics.

**Status: implemented and verified on 2026-11-28.** The
[final verification receipt](../artifacts/issue32-fix/verification.json) identifies
the exact source freeze, selected acceptance cases, retained reports and limits.

## Cause and resulting behavior

The old GUI checked configuration fields and called that result valid. It did
not perform placement until a run worker started. Preview sampled separately,
and launch did not retain its result. Initialization failure could also leave the
start receipt reporting a generic worker-stop message.

The reported configuration remains unchanged: 20 humans and 20 zombies in a
20 × 20 m world, seed 42, 2 m minimum separation, 15 m cross-type separation and
10,000 exact whole-configuration attempts. It is feasible, but ordinary exact
rejection is extraordinarily unlikely to find a legal sample within that budget.
The [approved review](EXACT_PLACEMENT_ISSUE_REVIEW.md) contains the reproduction,
independent feasible arrangement and probability-bound derivation.

The corrected GUI reports this exhaustion during preparation, retains the draft,
creates no simulation and explains that budget exhaustion does not prove
infeasibility. It does not silently change the world, population, distances,
seed, sampler or approximation approval. Successful preparation displays
**Ready to launch**, and launch reuses that state without sampling again.

| Before | Implemented behavior |
| --- | --- |
| Field validation implied launch readiness | GUI validation performs initialization, including placement and resulting-state validation. The lightweight HTTP/CLI check explicitly reports initialization as unchecked. |
| Preview and launch initialized independently | A server-owned, immutable artifact binds the complete configuration, seed, workspace, source/build versions and state checksum. |
| A batch could start before all seeds were checked | All requested seeds are prepared before any admission; bounded reservations protect their artifacts during creation. |
| Closing an editor could leave preparation running | Editor cancellation, disconnect and service shutdown cancel the owned reader; obsolete responses cannot restore readiness. |
| Startup receipts could lose the actual failure | Pending start receipts retain the root error and safely bounded structured details. |
| A lost create response could invite another launch | The editor reconciles the original command ID and immutable request. The attached input survives preview-cache expiry. |

Readiness covers initialization. Model/runtime setup, storage and later execution
retain their normal failure reporting; readiness is not a promise that every
subsequent operation must succeed.

## Implementation and compatibility

`InitializationPreparationService` calls the existing configuration initializer
in an isolated read worker. `PreparationResult`, `PlacementDiagnostics` and
`PreparedInitialization` separate initialized state, diagnostics and verified
reusable input. `PreparedInitializationRepository` owns retention and bounded
batch pins. `RunManager` attaches the input durably before catalog admission;
`RunWorker` verifies and consumes it when creating the new simulation.

The GUI's `InitializationSession` owns preparation generations and cancellation.
`ConfigurationEditor` owns draft edits, batch admission and receipt
reconciliation. React views remain functional components. See the
[initialization architecture](architecture/initialization.svg),
[initialization class diagram](classes/initialization.svg) and
[whole-project class atlas](classes/index.html).

Additional verification found and corrected these compatibility boundaries:

- Prepared-state serialization preserves mapping order through
  `InitializationStateCodec`. This keeps the initial agent scheduling order and
  subsequent keyed random draws identical to direct initialization, including
  the 1,000-agent GUI/CLI comparison.
- Legacy insertion-order role assignment carries an explicit `legacy_role_order`
  record through configuration resolution, preparation, command storage and
  managed restart. Historical semantic fingerprints retain their existing
  contract; the complete prepared configuration binding includes the effective
  order. Reordering a legacy input cannot reuse an incompatible artifact.
- `FailureDiagnostics` safely bounds optional exception fields. Invalid or
  recursive diagnostic values cannot replace the root startup error or strand a
  pending start receipt.
- The attached file and its newly created ancestor directory entries are
  synchronized before admission. Pre-admission persistence failure leaves no
  admitted run. Missing attached input never triggers an implicit resample.
- Custom configuration/worker providers are rejected explicitly when they do not
  support prepared creation. Their ordinary direct paths remain available;
  ontology-catalog subclass construction retains its extension contract.

The default preview cache permits 32 artifacts, 128 MiB total and 900 seconds of
idle retention. A batch can reserve up to eight inputs. Admission attaches an
independent durable copy to the run. Preparation audit data lives in manifest and
history metadata, outside semantic world state. See
[the API and ownership guide](INITIALIZATION.md) for exact operations and limits.

## Verification and preserved evidence

Verification uses [revision 3 of the source freeze](../artifacts/issue32-fix/production-freeze.json),
covering 416 implementation and verification files. The original acceptance
catalog is checked except for the full-duration 1,000-agent baseline. The full
baseline's 1,800 simulated seconds are not claimed as rerun for I32; the approved
scope is its complete initialization, preview, prepared start and termination.
The old deep-OOP differential corpus is also not claimed as rerun. Prepared/direct
comparison checks cover both history backends, initial queue order and subsequent
world states, events, decisions and random draws.

| Verification | Result and retained evidence |
| --- | --- |
| Original acceptance catalog | **543/543 selected cases passed**: 494 core, 6 integration, 38 browser, 2 statistical, 2 performance and 1 training. The browser receipt proves an exact union of the original 38 case IDs and source hashes, with no skips or changed assertions: [global gates](../artifacts/issue32-fix/regressions-revision3/qualification.json), [browser batches](../artifacts/issue32-fix/browser-batches-freeze3/combined.json). |
| Architecture and test harnesses | **146 architecture + 58 harness + 8 formal-harness tests passed**, together with the source audit: [gate logs and receipt](../artifacts/issue32-fix/regressions-revision3/qualification.json). |
| Preparation and bounded cache | **43 passed**: [report](../artifacts/issue32-fix/preparation-check-v7/report.json). |
| Safe failure diagnostics and provider compatibility | **22 passed**: [report](../artifacts/issue32-fix/failure-diagnostics-v2/report.json). |
| Legacy role ordering | **23 passed**: [report](../artifacts/issue32-fix/legacy-order-v2/report.json). |
| Managed creation, restart, idempotency, cancellation and durability | **17 passed**: [report](../artifacts/issue32-fix/integration-revision3/report.json). |
| CLI subprocess behavior | **3 passed**: [report](../artifacts/issue32-fix/cli-revision3/report.json). |
| GUI controller behavior | **21 passed**: [report](../artifacts/issue32-fix/gui/controller-checks-v6.json). |
| Dedicated I32 rendered-browser workflows | **12 Chromium + 12 Firefox flows passed**, covering the actual reported failure, preview reuse, batch preparation, edit invalidation, cancellation, recovery and narrow layout: [Chromium](../artifacts/issue32-fix/gui/browser-freeze3/chromium.json), [Firefox](../artifacts/issue32-fix/gui/browser-freeze3/firefox.json). The [cleanup audit](../artifacts/issue32-fix/gui/browser-freeze3/cleanup.json) records 12 completed owned runs, four cancelled readers, zero remaining writer leases and a stopped owned service. |
| 1,000-agent initialization and managed lifecycle | **Passed**, including 499,500 independently checked pairs, roles/infection/resources, true direct queue comparison and no second sampling: [report](../artifacts/issue32-fix/baseline-start-v3/report.json). All owned workers/readers exited and writer leases were released. |
| Installed distribution | **Passed**: all 124 packaged files match source; a fresh isolated installation uses the standard-library-only core and passes checkpoint continuation. Additional installed-wheel checks compare canonical and legacy prepared/direct execution and reproduce the reported exact failure: [wheel receipt](../artifacts/issue32-fix/distribution-revision3/wheel_verification.json), [preparation smoke](../artifacts/issue32-fix/distribution-revision3/preparation_smoke.json). |
| Diagrams and documentation | **Passed**: 484 definitions from 347 source files, 550 relationships, 18 class views, 10 architecture views and 2,130 links/fragments. Source relationships, browser inspection and narrow inspector layout are checked: [delivery receipt](../artifacts/issue32-fix/documentation/delivery-receipt-revision3.json). |

No ontology redefinition was required. All **44 canonical ontology and example
files are unchanged**, and all **62 formal checks passed**. The manifest's
requirements-source hash was refreshed to match the user-edited plan. Its prior
manifest, reports and release evidence were preserved before regeneration.
See the [formal receipt](../artifacts/issue32-fix/ontology/verification.json).

The [pre-implementation snapshot](../artifacts/issue32-fix/preservation/manifest.json)
retains 571 source files, including the original proposal and user plan. The
supplied test definitions and assertions are retained. Their source manifest
updates only the reviewed plan/manifest pins. The browser adapter's readiness
locator follows the new **Ready to launch** wording; its acceptance assertions
remain unchanged.

The [preservation audit](../artifacts/issue32-fix/preservation/final-audit-20261128T182201Z.json)
verifies all 571 snapshot hashes, 101 unchanged supplied test files including 55
Python modules, the user-edited plan, canonical ontology sources and prior formal
evidence. Both captured user failed-run records match all captured fields. Their
database files were inspected read-only and remained unchanged.

Earlier failing or interrupted verification attempts are retained with their
original results. Later qualification identifies the corrected build and fresh
passing evidence rather than overwriting those attempts. Existing user runs,
failed-run records and previous issue audit history are not migrated or erased.
The [first browser qualification summary](../artifacts/issue32-fix/gui/first-freeze-browser-summary.json)
records the initial scheduling-order regression and readiness-selector mismatch;
both are corrected in the passing final cases. A subsequent interrupted parent
process is documented in its [separate audit](../artifacts/issue32-fix/gui/freeze2-interruption-audit.json),
and is not counted as a passing gate. The final bounded batches each retain a
complete report and prove coverage of the unchanged original browser catalog.

## Using the update

Restart the service to load the new backend and refresh the browser to load the
rebuilt GUI. From the project directory:

```bash
./simulate shutdown
./simulate gui
```

The normal shutdown saves active managed runs according to the existing service
workflow. The verification work does not stop your own service or runs.

Open the configuration editor, select the intended sampler and use **Validate**
or **Preview placement**. After **Ready to launch**, launch normally. For a dense
exact scenario that exhausts its budget, explicitly choose how to revise the
experiment or opt into the disclosed relocation approximation. Increasing a
budget alone offers no practical guarantee.

The [GUI guide](GUI.md#placement-readiness-and-recovery),
[initialization guide](INITIALIZATION.md), and
[complete start/stop guide](START_STOP_GUIDE.md) describe these workflows.
