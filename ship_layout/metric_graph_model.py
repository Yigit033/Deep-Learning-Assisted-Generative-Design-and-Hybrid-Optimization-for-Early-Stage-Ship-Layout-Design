"""Shared architecture for the frozen engineering GINE checkpoint."""
import torch
from torch import nn
from torch.nn import functional as F
from torch_geometric.nn import GINEConv,global_mean_pool
from .engineering_features import NODE_DIM,EDGE_DIM

class MetricGNN(nn.Module):
    def __init__(self,mode,tm,ts,nm,ns,em,es):
        super().__init__()
        if mode not in ('graph','no_edges','tabular'):raise ValueError('unknown graph mode')
        self.mode=mode
        for k,v in (("tm",tm),("ts",ts),("nm",nm),("ns",ns),("em",em),("es",es)):self.register_buffer(k,v.clone())
        self.tab=nn.Sequential(nn.Linear(44,32),nn.ReLU(),nn.Linear(32,32),nn.ReLU())
        self.node=nn.Linear(NODE_DIM,32)
        self.convs=nn.ModuleList([GINEConv(nn.Sequential(nn.Linear(32,32),nn.ReLU(),nn.Linear(32,32)),edge_dim=EDGE_DIM) for _ in range(2)])
        self.norms=nn.ModuleList([nn.LayerNorm(32) for _ in range(2)])
        self.head=nn.Linear(32 if mode=="tabular" else 96,2)
    def forward(self,b):
        t=self.tab((b.tabular-self.tm)/self.ts)
        if self.mode!="tabular":
            h=self.node((b.x-self.nm)/self.ns)
            e=b.edge_index if self.mode=="graph" else b.edge_index[:,:0]
            a=(b.edge_attr-self.em)/self.es if self.mode=="graph" else b.edge_attr[:0]
            for conv,norm in zip(self.convs,self.norms):h=norm(h+F.relu(conv(h,e,a)))
            t=torch.cat([t,global_mean_pool(h,b.batch),h[b.target_mask]],dim=1)
        y=self.head(t);return 2*torch.sigmoid(y[:,0]),y[:,1]
