"""Independent network-aware ranking model, graph-edge and MLP controls."""
import torch
from torch import nn
from torch_geometric.nn import GINEConv,global_mean_pool
from .network_features import NAMES,NODE_DIM,EDGE_DIM

class NetworkGNN(nn.Module):
    def __init__(self,mode,tm,ts,nm,ns,em,es):
        super().__init__()
        if mode not in ("graph","no_edges","tabular"):raise ValueError("unknown model mode")
        self.mode=mode
        for k,v in (("tm",tm),("ts",ts),("nm",nm),("ns",ns),("em",em),("es",es)):self.register_buffer(k,v.clone())
        self.tab=nn.Sequential(nn.Linear(len(NAMES),32),nn.ReLU(),nn.Linear(32,32),nn.ReLU())
        self.node=nn.Linear(NODE_DIM,32)
        self.conv=nn.ModuleList([GINEConv(nn.Sequential(nn.Linear(32,32),nn.ReLU(),nn.Linear(32,32)),edge_dim=EDGE_DIM) for _ in range(2)])
        self.norm=nn.ModuleList([nn.LayerNorm(32) for _ in range(2)])
        self.head=nn.Linear(32 if mode=="tabular" else 96,1)
    def forward(self,b):
        t=self.tab((b.tabular-self.tm)/self.ts)
        if self.mode!="tabular":
            h=self.node((b.x-self.nm)/self.ns)
            e=b.edge_index if self.mode=="graph" else b.edge_index[:,:0]
            a=(b.edge_attr-self.em)/self.es if self.mode=="graph" else b.edge_attr[:0]
            for conv,norm in zip(self.conv,self.norm):h=norm(h+torch.relu(conv(h,e,a)))
            t=torch.cat([t,global_mean_pool(h,b.batch),h[b.target_mask]],1)
        return 2*torch.sigmoid(self.head(t).flatten())
