"""Local recurrent actors and independently parameterized value estimators."""
from __future__ import annotations

import torch
from torch import nn

from .encoding import BLOCKS, ENTITY_DIM, SELF_DIM, GLOBAL_DIM, HIDDEN_SIZE
from .candidates import CANDIDATE_DIM


def _mlp(input_size, output_size=HIDDEN_SIZE):
    return nn.Sequential(nn.Linear(input_size,HIDDEN_SIZE),nn.Tanh(),nn.Linear(HIDDEN_SIZE,output_size),nn.Tanh())


def _summaries(embeddings, mask):
    weight = mask.unsqueeze(-1).to(embeddings.dtype)
    count = weight.sum(1)
    mean = (embeddings*weight).sum(1)/count.clamp_min(1)
    maximum = embeddings.masked_fill(~mask.unsqueeze(-1),-torch.inf).amax(1)
    maximum = torch.where(count>0,maximum,torch.zeros_like(maximum))
    return mean,maximum,count


class LocalBackbone(nn.Module):
    """One entity MLP, per-kind self-query attention and private recurrence."""

    def __init__(self, hidden_size=HIDDEN_SIZE):
        super().__init__()
        if hidden_size != HIDDEN_SIZE:
            raise ValueError("v1 actor and memory schemas require 128 hidden units")
        self.hidden_size = hidden_size
        self.self_encoder = _mlp(SELF_DIM)
        self.entity_encoder = _mlp(ENTITY_DIM)
        self.role_embedding = nn.Embedding(5,16)
        self.attention = nn.ModuleDict({name:nn.MultiheadAttention(HIDDEN_SIZE,4,batch_first=True) for name in BLOCKS})
        self.project = _mlp(HIDDEN_SIZE+16+len(BLOCKS)*(3*HIDDEN_SIZE+1))
        self.recurrent = nn.GRUCell(HIDDEN_SIZE,HIDDEN_SIZE)

    def initial_state(self, batch_size=1, device=None):
        parameter = next(self.parameters())
        return torch.zeros(batch_size,HIDDEN_SIZE,dtype=parameter.dtype,device=device or parameter.device)

    def forward(self, batch, hidden=None):
        own = self.self_encoder(batch["self_features"])
        pieces = [own,self.role_embedding(batch["role_ids"])]
        for name in BLOCKS:
            tokens = self.entity_encoder(batch[name])
            mask = batch[name+"_mask"]
            mean,maximum,count = _summaries(tokens,mask)
            # MultiheadAttention cannot softmax an entirely masked row.
            safe_mask = mask.clone()
            safe_mask[:,0] |= ~mask.any(1)
            attended,_ = self.attention[name](own[:,None,:],tokens,tokens,key_padding_mask=~safe_mask,need_weights=False)
            attended = attended[:,0,:]*(count>0).to(own.dtype)
            pieces.extend((attended,mean,maximum,(count/128).clamp_max(1)))
        inputs = self.project(torch.cat(pieces,dim=-1))
        if hidden is None:
            hidden = self.initial_state(len(inputs),inputs.device)
        return self.recurrent(inputs,hidden)


class RecurrentActor(nn.Module):
    """Scores an exact retained candidate set; no global input or value head."""

    def __init__(self, species, hidden_size=HIDDEN_SIZE):
        super().__init__()
        if species not in ("Human","Zombie"):
            raise ValueError("An actor is specific to one biological species")
        self.species,self.hidden_size = species,hidden_size
        self.backbone = LocalBackbone(hidden_size)
        self.candidate_encoder = _mlp(CANDIDATE_DIM)
        self.query = nn.Linear(HIDDEN_SIZE,HIDDEN_SIZE,bias=False)
        self.candidate_bias = nn.Linear(HIDDEN_SIZE,1)
        nn.init.orthogonal_(self.query.weight,gain=.01)
        nn.init.zeros_(self.candidate_bias.bias)
        nn.init.orthogonal_(self.candidate_bias.weight,gain=.01)

    def initial_state(self, batch_size=1, device=None):
        return self.backbone.initial_state(batch_size,device)

    def forward(self, batch, hidden=None):
        state = self.backbone(batch,hidden)
        candidates = self.candidate_encoder(batch["candidates"])
        logits = (candidates*self.query(state)[:,None,:]).sum(-1)/(HIDDEN_SIZE**.5)+self.candidate_bias(candidates).squeeze(-1)
        mask = batch["candidate_mask"]
        if not bool(mask.any(-1).all()):
            raise ValueError("Every policy row needs a valid candidate")
        return logits.masked_fill(~mask,-torch.inf),state


class CentralizedCritic(nn.Module):
    """Advance once per global boundary, then reuse its focal-value method."""

    def __init__(self, species="Human", hidden_size=HIDDEN_SIZE):
        super().__init__()
        if species not in ("Human","Zombie") or hidden_size != HIDDEN_SIZE:
            raise ValueError("Unsupported critic species or recurrent dimension")
        self.species,self.hidden_size = species,hidden_size
        self.global_encoder = _mlp(GLOBAL_DIM)
        self.entity_encoder = _mlp(ENTITY_DIM)
        self.spatial_encoder = nn.Sequential(nn.Conv2d(8,16,3,padding=1),nn.Tanh(),
                                            nn.Conv2d(16,16,3,stride=2,padding=1),nn.Tanh(),
                                            nn.AdaptiveAvgPool2d((4,4)),nn.Flatten(),nn.Linear(256,HIDDEN_SIZE),nn.Tanh())
        self.project = _mlp(4*HIDDEN_SIZE+1)
        self.recurrent = nn.GRUCell(HIDDEN_SIZE,HIDDEN_SIZE)
        self.team_head = nn.Linear(HIDDEN_SIZE,1)
        self.individual_head = nn.Sequential(nn.Linear(2*HIDDEN_SIZE,HIDDEN_SIZE),nn.Tanh(),nn.Linear(HIDDEN_SIZE,1))

    def initial_state(self, batch_size=1, device=None):
        parameter = next(self.parameters())
        return torch.zeros(batch_size,HIDDEN_SIZE,dtype=parameter.dtype,device=device or parameter.device)

    def individual_value(self, embedding, focal):
        return self.individual_head(torch.cat((embedding,focal.detach()),dim=-1)).squeeze(-1)

    def forward(self, global_batch, team_hidden=None, focal=None):
        entities = self.entity_encoder(global_batch["entities"])
        mean,maximum,count = _summaries(entities,global_batch["entity_mask"])
        spatial = self.spatial_encoder(global_batch["grid"].permute(0,3,1,2))
        inputs = self.project(torch.cat((self.global_encoder(global_batch["features"]),spatial,mean,maximum,(count/1000).clamp_max(1)),dim=-1))
        if team_hidden is None:
            team_hidden = self.initial_state(len(inputs),inputs.device)
        embedding = self.recurrent(inputs,team_hidden)
        return {"team_value":self.team_head(embedding).squeeze(-1),
                "individual_value":self.individual_value(embedding,focal) if focal is not None else None,
                "hidden":embedding,"embedding":embedding}


class LocalCritic(nn.Module):
    """IPPO baseline with its own local encoder, recurrence and value heads."""

    def __init__(self, species="Human", hidden_size=HIDDEN_SIZE):
        super().__init__()
        if species not in ("Human","Zombie"):
            raise ValueError("Unsupported critic species")
        self.species,self.hidden_size = species,hidden_size
        self.backbone = LocalBackbone(hidden_size)
        self.team_head = nn.Linear(HIDDEN_SIZE,1)
        self.individual_head = nn.Sequential(nn.Linear(2*HIDDEN_SIZE,HIDDEN_SIZE),nn.Tanh(),nn.Linear(HIDDEN_SIZE,1))

    def initial_state(self, batch_size=1, device=None):
        return self.backbone.initial_state(batch_size,device)

    def individual_value(self, embedding, focal):
        return self.individual_head(torch.cat((embedding,focal.detach()),dim=-1)).squeeze(-1)

    def forward(self, local_batch, hidden=None, focal=None):
        embedding = self.backbone(local_batch,hidden)
        return {"team_value":self.team_head(embedding).squeeze(-1),
                "individual_value":self.individual_value(embedding,focal if focal is not None else embedding),
                "hidden":embedding,"embedding":embedding}
