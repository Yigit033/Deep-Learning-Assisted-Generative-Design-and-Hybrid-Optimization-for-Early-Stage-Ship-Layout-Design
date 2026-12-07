"""Candidate-conditioned graph features; no teacher information at inference."""
import torch
from torch import nn
from torch_geometric.data import Data
from torch_geometric.nn import GINEConv, global_mean_pool
from .learning_data import graph_features
from .tabular_features import FEATURE_NAMES

GRAPH_VERSION="candidate-gine-v1"
NODE_DIM=20
EDGE_DIM=3
HIDDEN=32


def candidate_graph(context,partial,target,candidate,*,tabular=None,state_graph=None):
    s=context.s
    g=graph_features(s,[(p,None,None) for p in partial],target) if state_graph is None else state_graph
    t=g["target_index"]
    placed={p.room_id:p for p in partial}
    action=[candidate.x/s.width,candidate.y/s.height,candidate.w/s.width,
            candidate.h/s.height,candidate.access[0]/s.width,candidate.access[1]/s.height]
    nodes=[]
    for i,(rid,x) in enumerate(zip(g["node_ids"],g["node_features"])):
        p=placed.get(rid)
        distance=(context.paths[candidate.access][p.access]/max(1,len(s.corridor)-1)) if p else 0.
        nodes.append(x+(action if i==t else [0.]*6)+[distance])
    edge_index=torch.tensor(g["edges"],dtype=torch.long).reshape(-1,2).t().contiguous()
    edge_attr=torch.tensor(g["edge_features"],dtype=torch.float32).reshape(-1,EDGE_DIM)
    mask=torch.zeros(len(nodes),dtype=torch.bool); mask[t]=True
    values=context.vector(partial,target,candidate) if tabular is None else tabular
    return Data(x=torch.tensor(nodes,dtype=torch.float32),edge_index=edge_index,
                edge_attr=edge_attr,target_mask=mask,
                tabular=torch.tensor([values],dtype=torch.float32))


class CandidateGNN(nn.Module):
    """Edge-aware graph encoder plus identical tabular context for each ablation."""
    def __init__(self,mean,scale,*,mode="graph"):
        super().__init__()
        if mode not in ("graph","no_edges","tabular"):
            raise ValueError("unknown model mode")
        self.mode=mode
        self.register_buffer("mean",torch.as_tensor(mean,dtype=torch.float32).clone())
        self.register_buffer("scale",torch.as_tensor(scale,dtype=torch.float32).clone())
        self.node=nn.Linear(NODE_DIM,HIDDEN)
        self.layers=nn.ModuleList([GINEConv(nn.Sequential(nn.Linear(HIDDEN,HIDDEN),
                                      nn.ReLU(),nn.Linear(HIDDEN,HIDDEN)),edge_dim=EDGE_DIM)
                                   for _ in range(2)])
        self.norms=nn.ModuleList([nn.LayerNorm(HIDDEN) for _ in range(2)])
        self.tab=nn.Sequential(nn.Linear(len(FEATURE_NAMES),HIDDEN),nn.ReLU())
        self.head=nn.Sequential(nn.Linear(HIDDEN*3 if mode!="tabular" else HIDDEN,HIDDEN),
                                nn.ReLU(),nn.Linear(HIDDEN,2))

    def forward(self,batch):
        tab=self.tab((batch.tabular-self.mean)/self.scale)
        if self.mode!="tabular":
            h=torch.relu(self.node(batch.x))
            ei,ea=batch.edge_index,batch.edge_attr
            if self.mode=="no_edges":
                ei,ea=ei[:,:0],ea[:0]
            for layer,norm in zip(self.layers,self.norms):
                h=norm(h+torch.relu(layer(h,ei,ea)))
            pooled=global_mean_pool(h,batch.batch)
            target=h[batch.target_mask]
            if target.shape!=pooled.shape:
                raise RuntimeError("one target per graph required")
            tab=torch.cat((tab,pooled,target),dim=1)
        raw=self.head(tab)
        return 2*torch.sigmoid(raw[:,0]),raw[:,1]
