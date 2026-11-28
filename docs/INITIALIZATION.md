# Initialization, readiness and prepared inputs

GUI **Validate**, **Preview placement** and **Launch run** share one initialization
preparation. A successful result contains the initial state that the new run will
use. A placement failure remains in the editor before a simulation run is created.
The [user workflow](GUI.md#placement-readiness-and-recovery), [architecture flow](architecture/initialization.svg)
and [class diagram](classes/initialization.svg) describe the same boundary.

## What readiness means

Preparation resolves the complete configuration, checks geometry/connectivity,
allocates agents/roles/infection, performs the selected placement algorithm and
validates the resulting initial state. It uses the normal `ConfigurationService`
rules and seed streams in an isolated reader process. It does not execute model
decisions, acquire a simulation writer lease or reserve a run identity.

For explicit coordinates, preparation validates those coordinates without
pretending they are random samples. Historical state imports retain their
separate import contract: agents may already have approached one another or
entered shelters. New-population spacing rules must not be imposed on historical
states. The initializer records which path actually produced the state.

Readiness is bound to the resolved configuration, seed, provider, source/build
versions and retained state's checksum. Changing any relevant input requires
preparation again. Readiness certifies initialization; later model/runtime setup,
filesystem operations and simulation execution can still fail for their own
reported reasons.

`InitializationStateCodec` preserves the insertion order of state mappings,
including the initial agent order, inside checksum-bound entry arrays. Sorting
JSON envelope keys therefore cannot change the first decision queue or subsequent
keyed random draws. The runtime value codec still preserves its supported scalar
and container types.

Configurations using historical `legacy_insertion_v1` role assignment retain
their human and zombie role-map order in an explicit `legacy_role_order` record.
The record lists each configured role exactly once; resolution restores that
order after JSON transport. Prepared inputs and their managed create requests
retain the record across retries and service restarts. Historical semantic
fingerprints keep their existing definition, while the complete prepared-input
configuration digest includes this order record so differently ordered legacy
inputs cannot accidentally share a prepared result.

## Exact and approximate placement

`placement.sampler="exact"` performs whole-configuration rejection. Each candidate
draws independent uniform positions from the type-appropriate static regions;
any violated pair separation rejects the whole candidate. Returned samples have
the required joint conditional distribution. A finite attempt budget cannot
guarantee a result, even when legal placements exist.

`placement.max_attempts` limits whole configurations for exact sampling.
`placement.max_point_attempts` limits point proposals in the static region and
also bounds relocation initialization work. Both are positive integers. The GUI
provides **Whole-configuration attempts** and **Per-point attempts** controls.
The same seed, parameters and budget repeat the same deterministic attempt
sequence; increasing a budget is not a guarantee of practical completion.

`placement.sampler="relocation"` requires `placement.allow_approximate=true`.
Finite relocation sweeps do not guarantee uniform mixing or success. All geometry,
population and separation requirements remain strict. Choosing Exact continues
to mean exact rejection even if imported metadata retains an old approximation
approval. Neither path lowers counts/distances or silently changes samplers.

Structured placement diagnostics identify the outcome, selected sampler, seed,
population, world dimensions, separation requirements and budgets/counters.
Exhaustion reports that no sample was found within the budget and explicitly
avoids claiming mathematical infeasibility. The original `PlacementError`
exception remains compatible with Python callers.

`FailureDiagnostics` bounds and safely copies optional exception metadata for
HTTP, CLI, reader transport and managed-worker responses. Broken properties,
recursive values, nonfinite numbers and oversized optional details are omitted;
they cannot replace the root startup failure or leave its pending start receipt
unresolved merely because diagnostic serialization failed.

## HTTP operations

Use the same local-service session/origin rules as the [managed HTTP examples](START_STOP_GUIDE.md#control-a-gui-managed-run-from-a-terminal).
Paths below are relative to the service origin and include `/api`.

| Operation | Request | Meaning |
| --- | --- | --- |
| `POST /api/config/validate` | Configuration object | Lightweight checks only. Returns `valid: true`, `resolved`, `validation_scope: "configuration"` and `initialization_status: "unchecked"`. This is not GUI readiness. |
| `POST /api/config/prepare` | `{ "config": {…}, "include_view": false }` | Checks actual initialization and retains a verified server-generated input. Success returns `validation_scope: "initialization"`, `initialization_status: "ready"`, `resolved`, `artifact_id` and `diagnostics`. |
| `POST /api/config/prepare` | Same configuration plus `"artifact_id": "…"` | Validates and reuses a matching retained input. `include_view: true` adds its preview view without sampling again. |
| `POST /api/config/preview` | Configuration object | Compatibility operation that prepares an input and returns its preview, diagnostics and artifact identifier. |
| `POST /api/config/preparations/pin` | `{ "artifact_ids": ["…"] }` | Temporarily protects up to eight prepared inputs for batch admission. Returns `pin_id`. |
| `POST /api/config/preparations/release` | `{ "pin_id": "…" }` | Releases that batch reservation. Release is cleanup; it cannot undo an admitted run. |
| `POST /api/runs` | Existing create request plus `prepared_artifact_id` | Validates the retained input before admission and attaches it to the new run. Existing direct create requests without a prepared identifier remain supported. |

For one prepared launch, submit the `resolved` configuration returned by
preparation and retain a stable `command_id`:

```json
{
  "config": { "...": "the resolved configuration returned by preparation" },
  "prepared_artifact_id": "the returned artifact identifier",
  "command_id": "a unique identifier retained for retries",
  "start": true,
  "wait_for_initialization": false
}
```

This is a request-shape illustration: replace the example `config` object with
the actual returned object. Do not submit browser-supplied world state as an
artifact. The identifier refers to a server-generated, workspace-bound record.

For a batch, prepare every requested seed before creating any run, pin the
complete successful set, admit each run with its own stable command ID, and
release the pin after submission/reconciliation. A failed seed produces no
partial batch admission. If an unrelated create/start failure occurs after some
runs were admitted, retain and report their run IDs and receipts.

After a lost create response, query the original command receipt and retry the
same request/ID where appropriate. Do not substitute a newly generated command
ID. An admitted run's attached input remains available even if the preview cache
expires. Reusing a prepared state for a genuinely independent create produces a
new run identity and private runtime; it does not share a mutable simulation.

Invalid, missing, expired, mismatched or incompatible artifacts are rejected;
they are not treated as permission to use unchecked coordinates. The GUI
regenerates recoverably stale preparations visibly. Direct API clients should
handle the returned structured code and prepare again when appropriate. Integrity
failures and unsupported custom providers require correction, not silent fallback.

## CLI and Python usage

The lightweight and complete checks are explicit:

```bash
python -m zombie_sim.cli validate configs/small.toml
python -m zombie_sim.cli validate configs/small.toml --preview
```

The first checks configuration fields. The second checks actual initialization
and reports readiness with initialization diagnostics. CLI validation does not
reserve a managed GUI run or issue a workspace artifact token; an ordinary direct
CLI run initializes normally from its configuration. The same placement rules,
seed streams and exhaustion semantics apply.

`Simulation` accepts an optional `initializer` collaborator for verified prepared
input. `PreparedInitialization.initialize(config)` returns a detached initial
state after checking compatibility; `Simulation` then assigns the fresh run ID,
builds its private runtime and publishes normal initial history. Preparation audit
information is recorded separately from semantic world state, so display/cache
metadata does not change game events or future keyed random draws.

`InitializationPreparationService` supports the standard configuration provider.
An incompatible custom configuration initializer or managed worker factory is
explicitly rejected for prepared creation. Its direct initialization path remains
available. A custom integration must preserve its provider hooks and establish
compatible bindings; it must not silently bypass custom initialization because a
default prepared state happens to be available.

## Ownership, cancellation and retention

| Owner | Responsibility |
| --- | --- |
| `InitializationSession` | GUI preparation generation, AbortController, configuration/seed-keyed ready results and batch reservation requests. |
| `ConfigurationEditor` | Editable draft, seed list, admission requests, partial batch reporting and original-command reconciliation. |
| `InitializationPreparationService` | Normal initialization in an isolated reader; returns immutable `PreparationResult` and `PlacementDiagnostics` records. |
| `InitializationStateCodec` | Preserve initial mapping order and supported runtime value types in the checksummed artifact. |
| `HTTPReadController` / `ReadPool` | Bind disconnect/cancellation to the exact owned reader process and clean its temporary result files. |
| `PreparedInitializationRepository` / `PreparedInitializationPort` | Atomic retained inputs, integrity/version/configuration/workspace checks, bounded eviction and pins. |
| `RunManager` | Verify before reservation, attach the durable input and reconcile a single create identity. |
| `RunWorker` / `PreparedInitialization` | Consume the attached input once for a new run; normal runtime setup and initial publication follow. Historical restore continues through the existing restore path. |
| `FailureDiagnostics` | Bound optional exception data while preserving startup failure reporting across process, HTTP and CLI boundaries. |

The default cache at the workspace's `.preparations` directory is bounded by
32 results and 128 MiB, with a 900-second idle lifetime. Repository constructor
options can adjust these limits. Batch pins are also time-bounded and released on
normal cleanup. A full cache with protected inputs reports capacity exhaustion
instead of evicting a currently reserved input or growing without a bound.

New managed runs retain `prepared-initialization.json` in their run directory,
independently of cache eviction. Their manifest/history metadata records the
artifact identity, checksum, configuration/seed/sampler and source/build bindings.
The attached file and its new ancestor directory entries are synchronized before
catalog admission, so a committed create does not depend on an unpersisted path.
Existing runs and earlier audit records are not rewritten. Build compatibility is
checked on consumption, rather than treating a checksum alone as a complete
compatibility claim.

Cancel or close the editor during preparation to stop its request. Late responses
from a replaced generation cannot restore a stale ready result. Service shutdown
also drains/cancels owned reader work. Once creation is admitted, browser
cancellation does not reverse the mutation: use its receipt and the ordinary
simulation termination controls. See the [complete start/stop guide](START_STOP_GUIDE.md).
