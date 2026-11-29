"""Deployable species actors with exact local-memory and artifact contracts."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import hashlib
import io
import json
import math
import os
from pathlib import Path
from random import Random
import tempfile

from ..entities import Decision, ObservationView
from ..modeling import ObjectDecisionModel
from .candidates import CANDIDATE_VERSION, CANDIDATE_DIM, NeutralCandidateGenerator, record
from .encoding import (ENCODER_VERSION, MEMORY_VERSION, HIDDEN_SIZE, ENTITY_DIM, SELF_DIM,
                       LocalEncoder, collate, empty_memory, update_dated_memory, validate_memory, apply_ablations, SCALES)

ARTIFACT_VERSION = "zombie-sim/marl-actor-v1"


def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def _source_dependencies():
    package = Path(__file__).resolve().parents[1]
    names = ("marl/candidates.py","marl/encoding.py","marl/networks.py","marl/model.py",
             "modeling.py","entities.py","domain.py","geometry.py","registry.py","domain_model/profiles.py","domain_model/roles.py")
    return [{"module":"zombie_sim."+name[:-3].replace("/","."),"sha256":hashlib.sha256((package/name).read_bytes()).hexdigest()} for name in names]


def _tensor_checksum(actor):
    digest = hashlib.sha256()
    for name,tensor in sorted(actor.state_dict().items()):
        tensor = tensor.detach().cpu().contiguous()
        digest.update(_canonical({"name":name,"shape":list(tensor.shape),"dtype":str(tensor.dtype)}))
        digest.update(tensor.numpy().tobytes())
    return digest.hexdigest()


def _atomic(path, content):
    path = Path(path)
    descriptor, temporary = tempfile.mkstemp(prefix="."+path.name+".",dir=path.parent)
    try:
        with os.fdopen(descriptor,"wb") as stream:
            stream.write(content); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary,path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class MARLModel(ObjectDecisionModel):
    version = "1.0.0"
    model_id = "marlHuman/v1"
    applicable_types = ("Human",)
    species = None

    def __init__(self, parameters: Mapping | None = None, *, species=None, actor=None):
        import torch
        from .networks import RecurrentActor
        parameters = dict(parameters or {})
        chosen_species = species or type(self).species or parameters.get("species")
        self._artifact_path = None
        self._artifact_manifest = None
        self._artifact_stat = None
        if parameters.get("artifact"):
            if actor is not None:
                raise ValueError("Supply either an artifact or actor weights")
            directory = Path(parameters["artifact"]).expanduser().resolve()
            manifest_bytes = (directory/"manifest.json").read_bytes()
            manifest = json.loads(manifest_bytes)
            if manifest.get("schema") != ARTIFACT_VERSION:
                raise ValueError("Unsupported MARL actor artifact schema")
            if chosen_species is not None and chosen_species != manifest.get("species"):
                raise ValueError("Artifact species does not match the registered model")
            chosen_species = manifest["species"]
            if chosen_species not in ("Human","Zombie") or manifest.get("model_id") != "marl"+chosen_species+"/v1" or manifest.get("applicable_types") != [chosen_species]:
                raise ValueError("Artifact species and model identity are inconsistent")
            expected = {"hidden_size":HIDDEN_SIZE,"entity_dim":ENTITY_DIM,"self_dim":SELF_DIM,"candidate_dim":CANDIDATE_DIM,
                        "attention_heads":4,"encoder_version":ENCODER_VERSION,"candidate_version":CANDIDATE_VERSION,"memory_version":MEMORY_VERSION}
            if manifest.get("architecture") != expected:
                raise ValueError("Actor architecture or encoder version is incompatible")
            if manifest.get("normalization") != {"kind":"fixed-physical-v1","scales":SCALES}:
                raise ValueError("Actor normalization parameters differ from the pinned encoder")
            if manifest.get("source_dependencies") != _source_dependencies():
                raise ValueError("Actor source dependencies differ from the pinned implementation")
            from ..artifact_pins import ontology_pin
            if manifest.get("ontology") != ontology_pin():
                raise ValueError("Actor ontology pin differs from the installed semantics")
            content = (directory/"weights.pt").read_bytes()
            if hashlib.sha256(content).hexdigest() != manifest.get("weights_sha256"):
                raise ValueError("Actor weights checksum mismatch")
            merged = {**manifest.get("parameters",{}),**parameters}
            # Explicit experimental variants retain the base weight identity;
            # their effective parameters are separately pinned by manifest().
            parameters = merged
            with torch.random.fork_rng(devices=[]):
                torch.manual_seed(0)
                actor = RecurrentActor(chosen_species)
            weights = torch.load(io.BytesIO(content),map_location="cpu",weights_only=True)
            if not isinstance(weights,dict) or not all(isinstance(value,torch.Tensor) for value in weights.values()):
                raise ValueError("Actor artifacts must contain only tensor weights")
            actor.load_state_dict(weights,strict=True)
            if _tensor_checksum(actor) != manifest.get("tensor_checksum"):
                raise ValueError("Actor tensor checksum mismatch")
            self._artifact_path = directory
            self._artifact_manifest = manifest
            self._artifact_manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
            self._artifact_stat = self._weight_stat()
        chosen_species = chosen_species or getattr(actor,"species",None) or "Human"
        if chosen_species not in ("Human","Zombie"):
            raise ValueError("MARL actors support Human or Zombie")
        if actor is None:
            with torch.random.fork_rng(devices=[]):
                torch.manual_seed(int(parameters.get("seed",0)))
                actor = RecurrentActor(chosen_species,int(parameters.get("hidden_size",HIDDEN_SIZE)))
        if actor.species != chosen_species:
            raise ValueError("Actor parameters belong to a different species")
        self.species = chosen_species
        self.model_id = "marl"+chosen_species+"/v1"
        self.applicable_types = (chosen_species,)
        parameters.setdefault("seed",0)
        parameters.setdefault("candidate_limit",128)
        parameters.setdefault("encoder_caps",{})
        parameters.setdefault("ablations",{})
        self.training_status = parameters.get("training_status", self._artifact_manifest.get("training_status","untrained") if self._artifact_manifest else "untrained")
        self.training_metadata = deepcopy(parameters.get("training_metadata",self._artifact_manifest.get("training_metadata",{}) if self._artifact_manifest else {}))
        self.device = str(parameters.get("device",next(actor.parameters()).device))
        self.actor = actor.to(self.device).eval()
        self.encoder = LocalEncoder(caps=parameters["encoder_caps"])
        self.generator = NeutralCandidateGenerator(parameters["candidate_limit"])
        super().__init__(parameters)

    def _weight_stat(self):
        stat = (self._artifact_path/"weights.pt").stat()
        return stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns

    def verify_artifact(self):
        if self._artifact_path is None:
            return True
        manifest = (self._artifact_path/"manifest.json").read_bytes()
        if hashlib.sha256(manifest).hexdigest() != self._artifact_manifest_digest:
            raise ValueError("Installed actor manifest changed")
        current = self._weight_stat()
        if current != self._artifact_stat:
            if hashlib.sha256((self._artifact_path/"weights.pt").read_bytes()).hexdigest() != self._artifact_manifest["weights_sha256"]:
                raise ValueError("Installed actor weights changed")
            self._artifact_stat = current
        return True

    def initial_memory(self, agent):
        if agent.biological_type != self.species:
            raise ValueError("Actor memory has incompatible species")
        return empty_memory()

    def encode_memory(self, memory):
        return json.loads(json.dumps(validate_memory(memory),allow_nan=False))

    def decode_memory(self, payload):
        return self.encode_memory(payload)

    def _local_memory(self, observation, memory):
        if observation.self_state.biological_type != self.species:
            raise ValueError("Actor biological type mismatch")
        if isinstance(memory,dict) and "$object_model_memory" in memory:
            if memory.get("$object_model_memory") != "v1" or memory.get("model_id") != self.model_id:
                raise ValueError("Incompatible object-model memory envelope")
            return self.decode_memory(memory["value"])
        return self.decode_memory(memory) if memory else self.initial_memory(observation.self_state)

    def _decisions(self, observations, memories, rngs):
        import torch
        if not len(observations) == len(memories) == len(rngs):
            raise ValueError("Decision batch lengths differ")
        if not observations:
            return []
        self.verify_artifact()
        ablations = self.parameters.get("ablations",{})
        local_memories,encodings,candidate_sets,filtered_observations = [],[],[],[]
        for observation,memory,rng in zip(observations,memories,rngs,strict=True):
            if observation.self_state.biological_type != self.species:
                raise ValueError("A species actor received an incompatible observation")
            filtered,memory = apply_ablations(observation,memory,ablations)
            local = update_dated_memory(filtered,memory)
            filtered_observations.append(filtered)
            local_memories.append(local)
            encodings.append(self.encoder.encode(filtered,local,ablations))
            candidate_sets.append(self.generator.generate(filtered,local,rng))
        batch = collate(encodings,candidate_sets,self.device)
        hidden = torch.tensor([local["hidden"] for local in local_memories],dtype=torch.float32,device=self.device)
        with torch.inference_mode():
            logits,new_hidden = self.actor(batch,hidden)
            probabilities = torch.softmax(logits,dim=-1).cpu().tolist()
            hidden_rows = new_hidden.cpu().tolist()
        decisions = []
        for observation,memory,candidates,probabilities,state,rng,encoding in zip(filtered_observations,local_memories,candidate_sets,probabilities,hidden_rows,rngs,encodings,strict=True):
            draw = rng.random()
            cumulative,index = 0.,len(candidates)-1
            for candidate_index,probability in enumerate(probabilities[:len(candidates)]):
                cumulative += probability
                if draw < cumulative:
                    index = candidate_index
                    break
            candidate = candidates[index]
            updated = update_dated_memory(observation,memory,hidden=state,last_action=candidate.intent)
            diagnostics = {"model_id":self.model_id,"model_version":self.version,"species":self.species,
                           "candidate_index":index,"log_probability":math.log(max(probabilities[index],1e-38)),
                           "candidate_audit":candidates.audit,"encoder_audit":encoding.audit,"training_status":self.training_status}
            decisions.append(Decision(candidate.intent,updated,diagnostics))
        return decisions

    def choose(self, observation: ObservationView, memory, rng: Random):
        return self._decisions([observation],[self.decode_memory(memory)],[rng])[0]

    def decide_batch(self, observations, memories, rngs):
        observations,memories,rngs = list(observations),list(memories),list(rngs)
        if not len(observations) == len(memories) == len(rngs):
            raise ValueError("Decision batch lengths differ")
        views = [ObservationView(observation) for observation in observations]
        local = [self._local_memory(observation,memory) for observation,memory in zip(views,memories,strict=True)]
        results = []
        for decision in self._decisions(views,local,rngs):
            intent,_,diagnostics = decision.to_result()
            results.append((intent,self._pack_memory(decision.memory),diagnostics))
        return results

    def manifest(self):
        import torch
        manifest = super().manifest()
        manifest.update(encoder_version=ENCODER_VERSION,memory_version=MEMORY_VERSION,candidate_version=CANDIDATE_VERSION,
                        species=self.species,training_status=self.training_status,tensor_checksum=_tensor_checksum(self.actor),
                        architecture=self._architecture(),torch_version=str(torch.__version__),
                        normalization={"kind":"fixed-physical-v1","scales":dict(SCALES)},
                        dependencies=manifest["dependencies"]+_source_dependencies())
        if self._artifact_manifest is not None:
            manifest.update(weights_sha256=self._artifact_manifest["weights_sha256"],artifact_manifest_sha256=self._artifact_manifest_digest)
            manifest["inference_overrides"] = {key:record(self.parameters[key]) for key in ("candidate_limit","encoder_caps","ablations")
                                               if record(self.parameters[key]) != self._artifact_manifest.get("parameters",{}).get(key,128 if key == "candidate_limit" else {})}
        return manifest

    @staticmethod
    def _architecture():
        return {"hidden_size":HIDDEN_SIZE,"entity_dim":ENTITY_DIM,"self_dim":SELF_DIM,"candidate_dim":CANDIDATE_DIM,
                "attention_heads":4,"encoder_version":ENCODER_VERSION,"candidate_version":CANDIDATE_VERSION,"memory_version":MEMORY_VERSION}

    def save(self, path, *, training_status=None, metadata=None):
        import torch
        from ..artifact_pins import ontology_pin
        directory = Path(path).expanduser().resolve()
        directory.mkdir(parents=True,exist_ok=True)
        parameters = self.parameters.to_record()
        parameters.pop("artifact",None)
        parameters.pop("device",None)
        parameters.pop("training_metadata",None)
        parameters.pop("training_status",None)
        content = io.BytesIO()
        torch.save({key:value.detach().cpu() for key,value in self.actor.state_dict().items()},content)
        weight_bytes = content.getvalue()
        manifest = {"schema":ARTIFACT_VERSION,"model_id":"marl"+self.species+"/v1","model_version":self.version,
                    "species":self.species,"applicable_types":[self.species],"architecture":self._architecture(),
                    "parameters":parameters,"source_dependencies":_source_dependencies(),
                    "ontology":ontology_pin(),
                    "normalization":{"kind":"fixed-physical-v1","scales":dict(SCALES)},
                    "weights_file":"weights.pt","weights_sha256":hashlib.sha256(weight_bytes).hexdigest(),
                    "tensor_checksum":_tensor_checksum(self.actor),"training_status":training_status or self.training_status,
                    "training_metadata":record(metadata if metadata is not None else self.training_metadata),
                    "torch_version":str(torch.__version__),"memory_version":MEMORY_VERSION,"encoder_version":ENCODER_VERSION}
        existing = directory/"manifest.json"
        if existing.exists():
            previous = json.loads(existing.read_bytes())
            if previous != manifest or hashlib.sha256((directory/"weights.pt").read_bytes()).hexdigest() != manifest["weights_sha256"]:
                raise FileExistsError("Actor artifacts are immutable; choose a new artifact directory")
            return directory
        _atomic(directory/"weights.pt",weight_bytes)
        _atomic(existing,_canonical(manifest))
        descriptor = os.open(directory,os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        return directory

    @classmethod
    def load(cls, path, parameters=None):
        return cls({**dict(parameters or {}),"artifact":str(Path(path).expanduser().resolve())})


class HumanMARLModel(MARLModel):
    species = "Human"
    model_id = "marlHuman/v1"
    applicable_types = ("Human",)


class ZombieMARLModel(MARLModel):
    species = "Zombie"
    model_id = "marlZombie/v1"
    applicable_types = ("Zombie",)
