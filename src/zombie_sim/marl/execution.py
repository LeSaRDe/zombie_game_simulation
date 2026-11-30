"""Explicit execution placement and bounded, observed CUDA evidence.

No simulator semantics or network weights live here. Profiler windows cover the
first forward of each registered network and first step of each optimizer.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import time


def configure_execution(device="cpu", cpu_threads=1):
    import torch
    requested = torch.device(device)
    if requested.type not in {"cpu", "cuda"}:
        raise ValueError("Execution requires cpu or a CUDA device")
    torch.set_num_threads(cpu_threads)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    if requested.type == "cuda":
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
        if os.environ["CUBLAS_WORKSPACE_CONFIG"] not in {":4096:8", ":16:8"}:
            raise ValueError("Deterministic CUDA requires CUBLAS_WORKSPACE_CONFIG=:4096:8 or :16:8")
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA requested but unavailable; CPU fallback is disabled")
        index = requested.index if requested.index is not None else torch.cuda.current_device()
        if index < 0 or index >= torch.cuda.device_count():
            raise ValueError("Requested CUDA device index is unavailable")
        torch.cuda.set_device(index)
        return f"cuda:{index}"
    return "cpu"


def prepare_network(module, device):
    """Prepare fixed-grid critic pooling without nondeterministic CUDA atomics.

The global encoder always supplies 16x16. After the stride-two convolution,
adaptive pooling 8x8 -> 4x4 is exactly disjoint 2x2 average pooling. Its fixed
kernel has a deterministic CUDA backward and has no parameters/state entries.
"""
    import torch
    from .networks import CentralizedCritic
    if str(device).startswith("cuda") and isinstance(module, CentralizedCritic):
        pool = module.spatial_encoder[4]
        if isinstance(pool, torch.nn.AdaptiveAvgPool2d):
            if pool.output_size != (4, 4):
                raise ValueError("Unexpected critic pooling geometry")
            module.spatial_encoder[4] = torch.nn.AvgPool2d(2, stride=2)
    return module.to(device)


def _devices(value):
    import torch
    if isinstance(value, torch.Tensor):
        return {str(value.device)}
    if isinstance(value, dict):
        return set().union(*(_devices(v) for v in value.values())) if value else set()
    if isinstance(value, (tuple, list)):
        return set().union(*(_devices(v) for v in value)) if value else set()
    return set()


class ExecutionProbe:
    """Observe tensor placement and capture small real kernel traces."""

    def __init__(self, device, output_dir, phase):
        import torch
        self.device = str(torch.device(device))
        if self.device == "cuda":
            self.device = f"cuda:{torch.cuda.current_device()}"
        self.directory = Path(output_dir).resolve() / "execution"
        self.phase, self.handles, self.traces = phase, [], []
        self.profiled, self.active = set(), None
        self.result = {"pid": os.getpid(), "started_unix": time.time(), "finished_unix": None,
                       "requested_device": self.device, "phase": phase, "actual_devices": {},
                       "input_devices": {}, "output_devices": {}, "gradients": {},
                       "forward_calls": {}, "cuda_kernel_events": 0, "trace_path": None,
                       "peak_cuda_bytes": 0, "deterministic_algorithms": torch.are_deterministic_algorithms_enabled(),
                       "tf32": False, "critic_pooling": "fixed-2x2-on-cuda"}
        if self.device.startswith("cuda"):
            torch.cuda.reset_peak_memory_stats(self.device)

    def _assert_device(self, values, label):
        devices = _devices(values)
        if devices and devices != {self.device}:
            raise RuntimeError(f"{label} executed on {sorted(devices)}, requested {self.device}")
        return sorted(devices)

    def _start(self, name):
        if not self.device.startswith("cuda") or name in self.profiled or self.active is not None:
            return False
        import torch
        self.directory.mkdir(parents=True, exist_ok=True)
        profiler = torch.profiler.profile(activities=[torch.profiler.ProfilerActivity.CPU,
                                                     torch.profiler.ProfilerActivity.CUDA])
        profiler.__enter__()
        self.active = (name, profiler)
        return True

    def _stop(self):
        if self.active is None:
            return
        name, profiler = self.active
        self.active = None
        profiler.__exit__(None, None, None)
        destination = self.directory / (self.phase + "-" + name.replace("/", "-") + ".json")
        profiler.export_chrome_trace(str(destination))
        content = destination.read_bytes()
        trace = json.loads(content)
        kernels = sum(event.get("cat") == "kernel" for event in trace.get("traceEvents", []))
        self.traces.append({"name": name, "path": str(destination), "sha256": hashlib.sha256(content).hexdigest(),
                            "cuda_kernel_events": kernels})
        self.result["cuda_kernel_events"] += kernels
        self.result["trace_path"] = self.result["trace_path"] or str(destination)
        self.profiled.add(name)

    def register(self, name, module):
        parameter_devices = {str(p.device) for p in module.parameters()}
        if parameter_devices != {self.device}:
            raise RuntimeError(f"{name} parameters on {parameter_devices}, requested {self.device}")

        def before(_module, inputs):
            self.result["input_devices"][name] = self._assert_device(inputs, name + " inputs")
            self._start(name)

        def after(_module, _inputs, outputs):
            self.result["output_devices"][name] = self._assert_device(outputs, name + " outputs")
            self.result["actual_devices"][name] = str(next(_module.parameters()).device)
            self.result["forward_calls"][name] = self.result["forward_calls"].get(name, 0) + 1
            if self.active is not None and self.active[0] == name:
                self._stop()

        def gradient(grad):
            self._assert_device(grad, name + " gradient")
            self.result["gradients"][name] = str(grad.device)
            return grad

        self.handles.extend((module.register_forward_pre_hook(before), module.register_forward_hook(after)))
        for parameter in module.parameters():
            if parameter.requires_grad:
                self.handles.append(parameter.register_hook(gradient))

    @contextmanager
    def window(self, name):
        started = self._start(name)
        try:
            yield
        finally:
            if started:
                self._stop()

    def close(self):
        import torch
        if self.result["finished_unix"] is not None:
            return self.result
        self._stop()
        for handle in self.handles:
            handle.remove()
        self.handles.clear()
        if self.device.startswith("cuda"):
            torch.cuda.synchronize(self.device)
            self.result["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(self.device)
        self.result["finished_unix"] = time.time()
        self.result["traces"] = self.traces
        return self.result

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
