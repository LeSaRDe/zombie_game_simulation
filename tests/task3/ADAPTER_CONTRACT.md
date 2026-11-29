# Binding contract

A binding is a Python factory, selected as `module:factory`, returning an object with:

```python
class Adapter:
    def execute(self, request: dict, context: dict) -> dict: ...
    def close(self) -> None: ...  # optional; errors fail the case
```

`execute` receives only a `task3/request-v1` object with `schema`, `operation`, and `inputs`. Context contains `schema="task3/context-v1"`, an absolute isolated `output_dir`, and `seed_namespace="task3-v1"`. No expected outputs, checks, suite IDs, or hidden targets are sent. Requests may encode an intentional nonfinite input as `{"$nonfinite":"nan"}` because literal nonfinite JSON is prohibited. Decode this only when a case explicitly requests an invalid-value probe.

The adapter returns `{"result": {...}, "trace": [...], "artifacts": [...]}`. `result` is required; the other fields are required by the relevant postchecks. All JSON numbers must be finite. A pass Boolean is not a result schema. Unsupported methods should raise `NotImplementedError`; dependency errors must propagate with useful diagnostics. The parent distinguishes startup failure (`NOT_RUN`) from connected execution failure (`ERROR`), independently of any status inside the product result.

The operation inventory and exact inputs are frozen in `fixtures/catalog.json`, grouped by namespace: `config`, `encoder`, `candidates`, `model`, `reward`, `returns`, `optimizer`, `collector`, `training`, `league`, `tuning`, `data`, `evaluation`, `emergence`, `artifact`, `serving`, and `resources`. Bind an operation by constructing its concrete fixture through public APIs, running the relevant production behavior, and extracting observations. Do not implement a second model, substitute the reference oracle, or return an answer based on case/operation recognition. Local translation between public API types and JSON is appropriate. Side-by-side reference/resumed and scalar/batched records must come from distinct real executions.

Fixture worlds for action witnesses use the existing independent simulation-test setup vocabulary; those fixtures include actual entity state, geometry, history and controlled random draws. The binding should construct the simulation from them, invoke real candidate generation, decode the selected intent, and submit it to the engine. It must not infer admission from candidate membership alone. For collector and training tests, use the simulator and real collector/trainer, retaining the actual decision ledger and optimizer event trace. Numerical kernel probes call production functions with literal input arrays; expected values are computed only in the parent suite.

Postcheck evidence:

- `decision_rows`: a nonempty `result` list of records carrying `world_id`, `controller_id`, `generation`, `ordinal`, `start`, and `end`; keys must be unique and elapsed time nonnegative.
- Training `trace`: `collection_complete` and `optimizer_step` records carrying `generation`; each optimization must follow completion of that generation. Include `result.adapter_type="production"` only when actual production paths ran. This label is additional provenance, never a substitute for the trace.
- `artifacts`: a nonempty list with `path` relative to the case output directory, `sha256` of raw bytes, and integer `size_bytes`. References must resolve to regular contained files with matching contents. Never unpickle arbitrary artifact bytes in the assertion layer.
- Full-world scale completion reports `final_time`, `terminal_reason`, and `final_living_population`; earlier-than-horizon completion is valid only at all-dead population zero.

Binding development begins only after production implementation is reported complete. Reading this catalog during model implementation violates the user's blind-test requirement. The runner and marker checks are guardrails, not a security sandbox against a malicious adapter. Audit the binding and retain provenance showing which public functions actually ran.
