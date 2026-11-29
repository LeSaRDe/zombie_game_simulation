"""Ontology-based, event-driven zombie simulation."""
from .build_identity import LOADED_BUILD_DIGEST as _loaded_build_digest

__version__ = "0.1.0"

# Lazy factories make optional learned policies available in spawned workers too.
# This imports neither PyTorch nor model weights.
from .marl.registration import bootstrap as _register_marl
_register_marl()


def __getattr__(name):
    modules = {
        "Simulation": "engine", "SimulationFramework": "framework", "Experiment": "framework",
        "ScenarioBuilder": "modeling", "ObjectDecisionModel": "modeling", "ModelRegistry": "modeling",
        "ExactTime": "entities", "HistoryCursor": "entities", "AgentIdentity": "entities",
        "WorldView": "entities", "AgentView": "entities", "ObservationView": "entities",
        "ActionIntent": "entities", "Decision": "entities",
        "MeasurementRegistry": "measurements", "PopulationMeasurement": "measurements",
        "TrainingPipeline": "training_pipeline", "EvaluationPipeline": "training_pipeline",
        "ConfigurationService": "config", "WorkspaceServices": "services",
        "SimulationServiceFactory": "core.composition",
    }
    if name in modules:
        from importlib import import_module
        value = getattr(import_module("." + modules[name], __name__), name)
        globals()[name] = value
        return value
    raise AttributeError(name)
