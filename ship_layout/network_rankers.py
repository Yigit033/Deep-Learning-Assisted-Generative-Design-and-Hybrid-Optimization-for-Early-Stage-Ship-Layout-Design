"""Explicit opt-in network checkpoints; immutable hash and schema checks."""
import hashlib,json
from pathlib import Path
from time import perf_counter
from math import isfinite
from .network_features import VERSION,NAMES,NODE_DIM,EDGE_DIM,NetworkEncoder,tensor
from .suite import canonical_hash

class NetworkModels:
    def __init__(self,root,*,trusted=False):
        if not trusted:raise PermissionError("trusted self-produced network artifact required")
        import torch
        from .network_model import NetworkGNN
        root=Path(root);r=json.loads((root/"training.json").read_text());p=r["protocol"]
        if p["version"]!=VERSION or p["features"]!=list(NAMES) or p["node_dim"]!=NODE_DIM or p["edge_dim"]!=EDGE_DIM or p["checkpoint_seed"]!=7 or canonical_hash(p)!=r["protocol_sha256"] or r["product_examples_used_for_training"] or r["real_training_actions"]:
            raise ValueError("network checkpoint contract mismatch")
        if len(r["results"])!=13 or r["parity_actions"]!=sum(x["actions"] for x in r["counts"].values()):raise ValueError("incomplete network audit")
        self.digests={}
        for name in ("pairwise.json","graph.pt","no_edges.pt","tabular.pt"):
            digest=hashlib.sha256((root/name).read_bytes()).hexdigest()
            if digest!=r["hashes"][name]:raise ValueError("network checkpoint digest mismatch")
            self.digests[name]=digest
        self.linear=json.loads((root/"pairwise.json").read_text())
        if self.linear["protocol_sha256"]!=r["protocol_sha256"] or len(self.linear["coef"])!=len(NAMES) or not all(isfinite(v) for v in [*self.linear["coef"],self.linear["bias"]]):raise ValueError("invalid linear model")
        self.models={}
        for mode in ("graph","no_edges","tabular"):
            cp=torch.load(root/(mode+".pt"),map_location="cpu",weights_only=True)
            if cp["mode"]!=mode or cp["protocol_sha256"]!=r["protocol_sha256"]:raise ValueError("network model provenance mismatch")
            st=cp["state_dict"];m=NetworkGNN(mode,*(st[k] for k in ("tm","ts","nm","ns","em","es")));m.load_state_dict(st,strict=True);m.eval()
            if not all(torch.isfinite(t).all() for t in m.state_dict().values()):raise ValueError("nonfinite checkpoint")
            self.models[mode]=m
    def ranker(self,c,mode):
        if c.circulation_network is None or mode not in ("pairwise","gnn","mlp"):raise ValueError("network model requires matching project")
        return NetworkRanker(c,self,mode)

class NetworkRanker:
    def __init__(self,c,models,mode):self.c=c;self.models=models;self.mode=mode;self.encoder=None
    def __call__(self,ctx,partial,target,candidates,check):
        import torch
        from torch_geometric.data import Batch
        from types import SimpleNamespace
        start=perf_counter();check()
        if self.encoder is None or self.encoder.ctx is not ctx:self.encoder=NetworkEncoder(self.c,ctx)
        values=[];graphs=[]
        for p in candidates:
            check()
            if self.mode=="gnn":graphs.append(tensor(self.encoder.encode(partial,target,p,check=check)))
            else:values.append(self.encoder.encode(partial,target,p,graph=False,check=check))
        feature=perf_counter()-start;start=perf_counter()
        with torch.inference_mode():
            if self.mode=="gnn":scores=self.models.models["graph"](Batch.from_data_list(graphs)).tolist()
            elif self.mode=="mlp":scores=self.models.models["tabular"](SimpleNamespace(tabular=torch.tensor(values,dtype=torch.float32))).tolist()
            else:scores=[sum(a*b for a,b in zip(v,self.models.linear["coef"]))+self.models.linear["bias"] for v in values]
        check()
        return scores,feature,perf_counter()-start
