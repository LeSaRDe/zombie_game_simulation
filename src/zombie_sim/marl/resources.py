"""Resource preflight and transparent experiment throughput/scope accounting."""
import importlib,math,shutil
from pathlib import Path


def preflight(device='cpu', *, dependencies=('torch',)):
    missing=[]
    for name in dependencies:
        try:importlib.import_module(name)
        except ImportError:missing.append(name)
    if missing:return {'status':'ERROR','missing_dependencies':missing,'allocated_workers':0}
    if device.startswith('cuda'):
        import torch
        if not torch.cuda.is_available():raise RuntimeError('CUDA requested but unavailable')
    return {'status':'READY','missing_dependencies':[],'allocated_workers':0}


def check_storage(path, projected_bytes=0, *, reserve_fraction=0., minimum_free_bytes=0, usage=None):
    if not 0<=reserve_fraction<1 or min(projected_bytes,minimum_free_bytes)<0:raise ValueError('Invalid storage budget')
    free=(usage or shutil.disk_usage)(Path(path)).free
    if free-projected_bytes<max(minimum_free_bytes,free*reserve_fraction):raise OSError('insufficient_storage')
    return {'free_bytes':free,'projected_bytes':projected_bytes,'remaining_bytes':free-projected_bytes}


def throughput(*,learning_decisions,wall_seconds,simulated_seconds,retained_bytes):
    values=(learning_decisions,wall_seconds,simulated_seconds,retained_bytes)
    if any(isinstance(x,bool) or not math.isfinite(x) or x<0 for x in values) or wall_seconds==0 or learning_decisions==0:raise ValueError('Positive time/decision denominators and finite counters required')
    return {'learning_decisions_per_second':learning_decisions/wall_seconds,'simulated_seconds_per_wall_second':simulated_seconds/wall_seconds,
            'bytes_per_learning_decision':retained_bytes/learning_decisions}


def run_scope(initial_population, final_time, horizon, *, terminal_reason=None, final_population=None, history_complete=False):
    if min(initial_population,horizon)<=0 or not 0<=final_time<=horizon:raise ValueError('Invalid scope counters')
    complete=final_time==horizon or (terminal_reason in ('all_dead','NO_LIVING_AGENTS') and final_population==0)
    return {'scope':'complete' if complete else 'prefix','full_baseline_qualified':initial_population==1000 and horizon==1800 and complete and history_complete}
