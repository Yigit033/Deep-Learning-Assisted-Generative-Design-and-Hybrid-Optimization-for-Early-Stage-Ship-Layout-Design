"""Trusted, hash-checked development model adapters."""
import hashlib
import json
from time import perf_counter
from .ml_baseline import FROZEN_HASH
from .tabular_features import FEATURE_NAMES,FEATURE_VERSION


def verify(path,report,key):
    data=json.loads(report.read_text(encoding="utf-8"))
    if (data["dataset_hash"]!=FROZEN_HASH or data["feature_version"]!=FEATURE_VERSION
        or data["holdout_files_read"] or hashlib.sha256(path.read_bytes()).hexdigest()!=data[key]):
        raise ValueError("model provenance or digest mismatch")
    return data


class TabularRanker:
    def __init__(self,path,report,*,trusted=False):
        # Hash verifies bytes, not authenticity; joblib can execute code.
        if not trusted:
            raise ValueError("explicit trust in self-produced joblib artifact required")
        meta=verify(path,report,"model_sha256")
        import joblib
        self.bundle=joblib.load(path)
        b=self.bundle
        if (b["dataset_hash"]!=FROZEN_HASH or b["feature_version"]!=FEATURE_VERSION
            or tuple(b["feature_names"])!=FEATURE_NAMES or b["selected"]!=meta["selection"]):
            raise ValueError("tabular model contract mismatch")
    def __call__(self,ctx,partial,target,candidates,check):
        import numpy as np
        start=perf_counter()
        values=[]
        for p in candidates:
            check()
            values.append(ctx.vector(partial,target,p))
        x=np.asarray(values,dtype=float)
        feature=perf_counter()-start
        check(); start=perf_counter()
        c=np.clip(self.bundle["regressor"].predict(x),0,2)
        p=self.bundle["classifier"].predict_proba(x)[:,1]
        return p*c+(1-p)*2,feature,perf_counter()-start


class GraphRanker:
    def __init__(self,path,report):
        import torch
        from .graph_learning import CandidateGNN,GRAPH_VERSION
        meta=verify(path,report,"checkpoint_sha256")
        b=torch.load(path,map_location="cpu",weights_only=True)
        if (meta["graph_version"]!=GRAPH_VERSION or b["graph_version"]!=GRAPH_VERSION
            or b["dataset_hash"]!=FROZEN_HASH or b["feature_version"]!=FEATURE_VERSION
            or tuple(b["feature_names"])!=FEATURE_NAMES or b["mode"]!="graph" or b["seed"]!=7):
            raise ValueError("graph model contract mismatch")
        torch.set_num_threads(1)
        state=b["state_dict"]
        self.model=CandidateGNN(state["mean"],state["scale"],mode="graph")
        self.model.load_state_dict(state,strict=True)
        self.model.eval()
    def __call__(self,ctx,partial,target,candidates,check):
        import torch
        from torch_geometric.loader import DataLoader
        from .graph_learning import candidate_graph
        start=perf_counter(); graphs=[]
        for p in candidates:
            check()
            graphs.append(candidate_graph(ctx,partial,target,p))
        feature=perf_counter()-start
        start=perf_counter(); scores=[]
        with torch.inference_mode():
            for batch in DataLoader(graphs,batch_size=64,shuffle=False):
                check()
                c,l=self.model(batch)
                p=torch.sigmoid(l)
                scores.extend((p*c+(1-p)*2).tolist())
        return scores,feature,perf_counter()-start
