# I28–I31 responsiveness fixes

**Implemented and qualified: all 12 release gates pass.** The user approved the [reviewed proposal](POST_OOP_ISSUE_REVIEW.md) on 2026-11-28. The [combined verification record](../artifacts/issues28-31-fix/verification.json) binds the final sources, installed wheel, acceptance results and retained baseline audit. Earlier investigations, superseded attempts and P1–P7/I01–I27 audit history are retained.

## Behavior

| Issue | Implemented change | Evidence and limits |
| --- | --- | --- |
| I28: termination waits for a complete decision batch | A guarded FIFO termination probe cancels unpublished preparation; the whole scheduled boundary is restored. Atomic publication/checkpoint protocols finish safely. Receipt and worker cleanup remain distinct. | Four final-build dense first/later-batch runs with 1/4 workers applied in 0.064–0.106 s and cleaned up within 0.434 s, with unchanged prior commits/checkpoints and stable post-receipt boundaries. Arbitrary custom calls still need to return safely. |
| I29: dense simulation and history projection overhead | Per-decision perceived routing reuses normalized geometry and bounded directed visibility checks. Typed membership/scalar reads avoid record encoding. Dated default observation projections remain detached and custom evaluators bypass caching. Compact scene queries avoid copying discarded action history. | Three fresh alternating pairs on final source reduced median engine time from 66.290 s to 37.053 s through time 5: 44.1% less elapsed time. All 12 sampled worlds, events, decisions/observations and normalized durable continuation states matched; separate worker 1/2/4 comparisons also matched. |
| I30: applied commands keep controls disabled during display loading | Execution pending ends at the authoritative receipt. View/catalog refreshes have separate lifecycles. Unknown outcomes retain the original identity and payload for reconciliation. | Chromium/Firefox cover held, failed and aborted reads, lost acknowledgements, guarded stale-client rejection and retry. |
| I31: playback repeatedly cancels slow reads | `ReplaySession` owns one read and one coalesced target. Pause permits the current read to finish; explicit seeks/context changes invalidate it. Starting replay waits for an explicit manual seek to finish. | Both browsers cover 0/900/2,100 ms responses, exact cursors, one in-flight read, pause, explicit seek and run changes. Full replay ledger dumps remain unchanged. |

Observed timings are shared-host measurements, not deadlines or real-time guarantees. Dense live browser tests progressed with ordinary and 1,200 ms delayed readers, maintained a single queued frame, reported no page errors and terminated cleanly.

Independent final review also found that an exception while publishing the optional cleanup phase could prevent resource cleanup. This was corrected within I28: operational phase reporting is best effort and cannot control semantic execution, mask a checkpoint error, or prevent closing resources. Authoritative command, commit and publication failures still propagate. Cleanup attempts all safe releases, preserves the first error, and retains the lease if simulation shutdown is unconfirmed. Five additional regression methods cover these failures and preserve the terminal receipt. The first release qualification attempt was interrupted for this correction; its logs and committed baseline prefix remain retained and are not counted as passing release evidence.

The full non-baseline acceptance run passed all 543 cases. Its differential verifier initially rejected the historical manifest after the approved task-plan reference refresh. The verifier now checks exact archived/current manifest and plan-file hashes, proves the manifests differ only in their plan reference, and validates the recorded match flag in both world and runtime configuration. Only those six verified provenance paths are projected out; every other gameplay, observation and continuation field remains compared. The fresh comparison passes all 78 cases, including checkpoint/journal continuation; ten negative checks and independent review verify that corruption and gameplay/runtime changes still fail. Raw captures and the original failed reports remain retained. [Provenance correction](../artifacts/issues28-31-fix/differential-provenance-fix/README.md).

The final source freeze's v5 amendment updates only the verification source-pin manifest. Every production and executable acceptance-test byte is identical to v4, so the existing wheel, managed/browser checks and completed original baseline retain their execution identity. The [amendment receipt](../artifacts/issues28-31-fix/verification-only-amendment.json) records that distinction; the final source audit passes all 93 pins.

## Preserved contracts

All 44 canonical ontology/fixture source hashes are unchanged; fresh formal validation passes 62/62. Only the edited task plan's provenance reference and new validation/package evidence were refreshed. Previous manifests, reports and release package were archived first. See [ontology integrity](../artifacts/issues28-31-fix/ontology-integrity.json).

The original 51 test modules retain their bytes and assertions; four additional architecture test modules cover these issues. No simulation identities, clocks, action contracts, visibility, random outcomes, event ordering, model method signatures or existing checkpoints/history were removed or weakened. See [test integrity](../artifacts/issues28-31-fix/test-integrity.json).

OOP ownership remains explicit: `PreparationControl` is operational and transient; `GameRuleSet` receives no command database. `RoutingScope` owns bounded geometry workspaces during one model call and clears them on exit, including exceptions. `RoutingWorkspace` knows only the geometry supplied by the policy, uses a bounded cache, and preserves directed collision arithmetic and route ordering. The policy file remains byte-identical to its preserved version, so model artifact pins stay valid. `SceneHistoryPort` is optional; alternate adapters and custom projectors/renderers/measurements retain their full-input fallback. Full-state/research/export queries remain complete.

Runtime-v2 checkpoints deliberately pin the entire executable build. They still require that original build or a separately verified migration; this existing strict rejection is not bypassed. Legacy checkpoints with compatible model/ontology pins and same-build checkpoints retain their supported continuation paths. Historical viewing remains available across builds.

Compressed anchors still require decoding and checksum verification. The compact reader removes avoidable action-history copies; it does not promise constant-time access to arbitrarily old compressed histories. Scene output is checked against the full-history oracle, including exact cursor, movement, conversion, replacement/removal patches, custom extensions, corruption and legacy anchors.

## Verification records

- [I28 focused tests and managed run matrix](../artifacts/issues28-31-fix/i28/IMPLEMENTATION_EVIDENCE.md); [final-build managed matrix](../artifacts/issues28-31-fix/i28/managed-matrix-v4.json); [independent review and cleanup correction](../artifacts/issues28-31-fix/final-review/FINAL_REVIEW.md).
- [I29 final implementation and exact geometry/observation checks](../artifacts/issues28-31-fix/i29/IMPLEMENTATION_V3.md); [final measurements](../artifacts/issues28-31-fix/i29/FINAL_RESULTS.md); [paired performance/semantic comparison](../artifacts/issues28-31-fix/i29/qualified-paired-comparison.json).
- [Scene regression results](../artifacts/issues28-31-fix/scene/final-green.log); [final-build aged-history scene equality and timing](../artifacts/issues28-31-fix/scene/aged-history-v4/report.json).
- [GUI controller, Chromium/Firefox and dense-live qualification](../artifacts/issues28-31-fix/gui/REPORT.md).
- [Final clean installed-wheel and unchanged historical SDK checks](../artifacts/issues28-31-fix/distribution-v4/issues28_31_sdk.json); [packaged-file verification](../artifacts/issues28-31-fix/distribution-v4/wheel_verification.json). All 121 packaged source/assets match the final freeze, including the cleanup correction. The preceding v3 wheel and its results remain retained.
- [Browser inspection of all 17 class views and nine architecture views](../artifacts/issues28-31-fix/diagrams-v5/report.json).
- [Production source freeze](../artifacts/issues28-31-fix/production-freeze.json); prior freeze and red/intermediate results remain alongside it.

| Final qualification | Result |
| --- | --- |
| Original acceptance catalog | **544/544 pass**, including 38 browser cases and the complete baseline; no failures, errors or skips in the qualified results |
| Architecture, harness and formal-harness unit checks | **146 + 58 + 8 pass** |
| Formal ontology validation | **62/62 pass**; all 44 normative ontology/example files unchanged |
| Preserved-engine differential comparisons | **78/78 pass**; original raw captures and checkpoint/journal prefixes unchanged |
| GUI regression workflows | **11 per browser** in Chromium and Firefox, 20 controller groups, type checking, and both normal/delayed dense live workflows pass |
| Installed package and SDK | All **121 packaged files** match final production bytes; unchanged historical SDK checks pass |
| Architecture documentation | **459 definitions**, 17 class views and nine architecture views; source inventories, links and browser inspection pass |

The unchanged original **1,000-agent / 1,800-second baseline passed** in 36,129 seconds of wall time (about 10 hours, including complete result collection and retention). Its final physical revision is **1,091,736**. This is the full original scenario, not a shortened prefix or resumed substitute. The retained ledger is 26,982,576,128 bytes; the [completion audit](../artifacts/issues28-31-fix/full-baseline-v4/completion-audit/audit.json) passes all 16 checks, including a streamed full-file SHA-256 match, SQLite integrity, exact final world/runtime time and revision, transaction receipts and absence of pending commands. Execution source hashes remained unchanged during the run. Full-history research exports remain expensive; these timings are separate from the paired dense-engine measurements above.

The [combined report](../artifacts/issues28-31-fix/verification.json) explicitly records the superseded provenance-verifier failures. The [initial interrupted baseline](../artifacts/issues28-31-fix/full-baseline/interruption.json), its committed prefix and its logs also remain retained. The passing provenance rerun and final source audit replace only those named verification results; no gameplay comparison or acceptance assertion was weakened.

Restart the web service after backend changes to load these fixes, following the [start/stop guide](START_STOP_GUIDE.md#shut-down-and-restart-the-web-service). Existing runtime-v2 checkpoints retain the original-build requirement described above.

## Where to look in the code

| Responsibility | Owner |
| --- | --- |
| Safe terminal preparation cancellation | `execution/preparation_control.py`, `SchedulerService`, `DecisionService`, `ParallelExecutor`, `RunWorker` |
| Complete rollback or durable publication | `ScheduledBoundary`, `Simulation._run_rule`, `StateCoordinator`, `UnitOfWork` |
| Perceived routing and detached dated reads | `RoutingScope`, `RoutingWorkspace`, `ReadProjection`, `_RecordCollection` |
| Compact verified scene queries | `SceneHistoryPort`, `SceneHistoryProjection`, `History`, `InMemoryHistory`, `VisualizationService`, `HistoryQueryService` |
| Receipt/display independence and playback | `ExecutionSession`, `ReplaySession`, `ViewSession`, functional `Workspace` |

The [architecture atlas](architecture/index.html), [class atlas](classes/index.html), [ontology map](ONTOLOGY_IMPLEMENTATION_MAP.md), [extension migration guide](DEEP_OOP_EXTENSION_MIGRATION.md), [GUI guide](GUI.md), [user guide](USER_GUIDE.md), and [start/stop guide](START_STOP_GUIDE.md) explain these owners and user-facing behavior.
