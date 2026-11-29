# Task 3 independent acceptance suite

This suite was authored from the approved Task 3 testing plan, matrix, decision proposal and ontology before model implementation. The semantic freeze receipt is in `artifacts/task3-tests/suite-authoring/semantic-freeze.json`. Production workers were given only freeze metadata. Product semantics contain 280 concrete cases covering the 108 non-harness matrix families; the independent harness covers the remaining eight families. Coverage means an executable case exists, not that the corresponding product behavior passes.

Run from the repository root with Python 3.11 or later:

```sh
python3 -m tests.task3.audit_suite
python3 -m tests.task3.harness.run --output artifacts/task3-tests/harness-NEW
python3 -m tests.task3.run_acceptance --output artifacts/task3-tests/no-adapter-NEW
python3 -m tests.task3.run_acceptance --adapter module:factory --profile cpu-core --output artifacts/task3-tests/core-NEW
python3 -m tests.task3.audit_suite --evidence artifacts/task3-tests/core-NEW
```

Every output path must be new. Existing evidence is never overwritten. Source pins are checked without automatic refresh. The first command performs no product execution. Without an adapter, acceptance returns `NOT_RUN` and exits 2. With an adapter, missing operations, missing dependencies, crashes, assertion failures, leaked children and timeouts fail with exit 1. Exit 0 means all selected cases passed; it never turns a partial profile into overall product or scientific qualification.

Profiles are `cpu-core` (default), `cpu-training`, `integration`, `browser`, `scale`, and the explicitly optional `optional-mid-resume`. Repeat `--profile` to combine them; `--profile all` includes optional cases too. Use `--case T3-TIME-001` for an entire family or a full case ID for one variant. Empty filters are errors. Each run reports omitted families and profiles. Full readiness additionally requires the existing Task 2 regression suite and the approved experimental gates. CPU-first training is the supported planning baseline; GPU/cloud scaling remains optional.

`spec/` contains declarative inputs and assertions. `fixtures/catalog.json` freezes their concrete expansion. `oracles/math.py` is scalar reference arithmetic, independent of production code and tensor libraries. `assertions.py` adds strict response and trace checks to the legacy independent assertion utility. `suite.py` audits IDs, requirements, nonempty assertions, profiles, request hashes and matrix coverage. `run_acceptance.py` starts one isolated process per case, retains raw requests/responses/logs, contains child processes, verifies assertions in the parent and commits hashed evidence only after reporting. Adapter requests exclude expected answers. Production runner workers do not import the acceptance catalog or numeric oracle modules.

The harness deliberately uses faulty doubles under a separate `harness.*` operation namespace. Doubles carry a rejection marker and cannot be product adapters. Harness qualification covers source drift, bad assertions, missing adapters, unsupported operations, timeouts, cleanup exceptions, worker leaks, pass-only responses, source/oracle boundaries, immutable evidence and qualification scope. Its mutation report identifies the individual frozen assertions that reject controlled semantic defects. These probes qualify detection mechanisms; later integration fault injection must demonstrate the path through the completed product.

Artifact evidence is content addressed and retained with request, response, child receipt, case receipt, selection, aggregate report and a run manifest. `COMMITTED` contains the manifest hash. Missing, changed or incomplete artifacts fail verification. A report does not count as evidence of an operation whose adapter merely claims a pass flag: concrete fields are checked, and training/artifact tests additionally demand actual trace or file evidence. The adapter author remains responsible for binding those fields to real implementation operations, never returning a hardcoded expected result.

Independent numeric assertions use absolute tolerance `1e-6` unless a case declares `1e-9`. Recursive neural batch/permutation comparisons allow `atol=1e-6, rtol=1e-5`, while IDs, strings, Boolean values, intent structures and record cardinalities remain exact. All nonfinite response values are rejected. No assertion treats an absent mandatory value, missing parent, empty wildcard, or Boolean count as a valid numerical result.
