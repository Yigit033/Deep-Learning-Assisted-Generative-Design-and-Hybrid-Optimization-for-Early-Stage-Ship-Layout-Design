"""Frozen engineering models, soft ordering only, new context per solve."""
import hashlib,json
from pathlib import Path
from time import perf_counter
from .frozen_models import METRIC_V2_DATASET_HASH as FROZEN_HASH
from .engineering_features import EngineeringEncoder,FEATURE_VERSION,FEATURE_NAMES,GRAPH_VERSION,pyg_data

ML_SHA="dca310e20ced90551fd210440427040f3687138d7bd2387cf1e48d4108f87d6e"

class MetricModels:
    def __init__(self,root,*,trusted=False):
        if not trusted:raise ValueError("self-produced pinned joblib artifact must be explicitly trusted")
        import joblib,torch
        from .metric_graph_model import MetricGNN
        root=Path(root);start=perf_counter()
        self.report=json.loads((root/"report.json").read_text())
        r=self.report
        if (r["dataset_hash"]!=FROZEN_HASH or r["feature_version"]!=FEATURE_VERSION or r["graph_version"]!=GRAPH_VERSION
                or r["holdout_files_read"] or r["real_vessel_training_actions"]!=0 or r["train_actions"]!=1082 or r["validation_actions"]!=247
                or r["ml"]["sha256"]!=ML_SHA):
            raise ValueError("training report provenance mismatch")
        self.digests={}
        for name,expected in (("metric-ml.joblib",ML_SHA),("metric-gnn.pt",r["gnn"]["checkpoint_sha256"])):
            digest=hashlib.sha256((root/name).read_bytes()).hexdigest()
            if digest!=expected:raise ValueError("model digest mismatch")
            self.digests[name]=digest
        self.digests["report.json"]=hashlib.sha256((root/"report.json").read_bytes()).hexdigest()
        b=joblib.load(root/"metric-ml.joblib");self.bundle=b
        if (b["dataset_hash"]!=FROZEN_HASH or b["feature_version"]!=FEATURE_VERSION or tuple(b["feature_names"])!=FEATURE_NAMES
                or b["selection"]!=r["ml"]["selection"] or b["regressor_dim"]!=44 or b["classifier_dim"]!=26
                or b["selection"]!={"regressor":"xgb_44","classifier":"logistic_26"}):
            raise ValueError("ML bundle mismatch")
        g=torch.load(root/"metric-gnn.pt",map_location="cpu",weights_only=True)
        if (g["dataset_hash"]!=FROZEN_HASH or g["feature_version"]!=FEATURE_VERSION or tuple(g["feature_names"])!=FEATURE_NAMES
                or g["graph_version"]!=GRAPH_VERSION or g["mode"]!="graph" or g["seed"]!=7):
            raise ValueError("GNN checkpoint contract mismatch")
        state=g["state_dict"]
        self.graph=MetricGNN("graph",*(state[k] for k in ("tm","ts","nm","ns","em","es")))
        self.graph.load_state_dict(state,strict=True);self.graph.eval()
        torch.set_num_threads(1)
        self.load_s=perf_counter()-start

    def ml(self,values,mode):
        import numpy as np
        x=np.asarray(values,dtype=float);b=self.bundle
        if x.ndim!=2 or x.shape[1]!=44 or not np.isfinite(x).all():raise ValueError("invalid metric features")
        if mode=="pairwise":
            return b["pairwise"].decision_function(b["pairwise_scaler"].transform(x))
        if mode!="combined":raise ValueError("unknown ML mode")
        c=np.clip(b["regressor"].predict(x[:,:b["regressor_dim"]]),0,2)
        p=b["classifier"].predict_proba(x[:,:b["classifier_dim"]])[:,1]
        return p*c+(1-p)*2

    def ranker(self,contract,mode):
        return MetricRanker(self,contract,mode)

class MetricRanker:
    def __init__(self,models,contract,mode):
        if mode not in ("pairwise","combined","gnn"):raise ValueError("unknown ranking mode")
        self.models=models;self.contract=contract;self.mode=mode;self.encoder=None

    def __call__(self,ctx,partial,target,candidates,check):
        start=perf_counter();check()
        if self.encoder is None or self.encoder.ctx is not ctx:
            self.encoder=EngineeringEncoder(self.contract,ctx,check=check if getattr(ctx,'cache_geometry',False) else None)
        check();values=[];graphs=[]
        for p in candidates:
            check();v=self.encoder.vector(partial,target,p)
            if self.mode=="gnn":graphs.append(pyg_data(self.encoder.graph(partial,target,p,tabular=v)))
            else:values.append(v)
        feature_s=perf_counter()-start;start=perf_counter();check()
        if self.mode!="gnn":
            scores=self.models.ml(values,self.mode)
        else:
            import torch
            from torch_geometric.data import Batch
            scores=[]
            with torch.inference_mode():
                for i in range(0,len(graphs),64):
                    check();c,l=self.models.graph(Batch.from_data_list(graphs[i:i+64]))
                    p=torch.sigmoid(l);scores.extend((p*c+(1-p)*2).tolist())
        return scores,feature_s,perf_counter()-start
