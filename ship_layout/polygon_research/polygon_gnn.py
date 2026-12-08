"""Dense masked, edge-aware message passing; graph and no-edge controls."""
import torch
from torch import nn
from .polygon_features import NODE_DIM,EDGE_DIM,TAB_DIM

class PolygonGNN(nn.Module):
    def __init__(self,mode="graph",hidden=32):
        super().__init__()
        if mode not in ("graph","no_edges"):raise ValueError("unknown graph mode")
        self.mode=mode;self.embed=nn.Linear(NODE_DIM,hidden)
        self.messages=nn.ModuleList([nn.Sequential(nn.Linear(2*hidden+EDGE_DIM,hidden),nn.ReLU(),nn.Linear(hidden,hidden)) for _ in range(2)])
        self.updates=nn.ModuleList([nn.Sequential(nn.Linear(2*hidden,hidden),nn.ReLU()) for _ in range(2)])
        self.head=nn.Sequential(nn.Linear(2*hidden+2,hidden),nn.ReLU(),nn.Linear(hidden,1))
    def forward(self,nodes,edges,mask,tab):
        h=torch.relu(self.embed(nodes));m=mask.unsqueeze(-1)
        n=h.shape[1];links=(mask[:,:,None]&mask[:,None,:])&~torch.eye(n,device=h.device,dtype=torch.bool)[None]
        for msg,update in zip(self.messages,self.updates):
            if self.mode=="graph":
                a=h[:,:,None,:].expand(-1,-1,n,-1);b=h[:,None,:,:].expand(-1,n,-1,-1)
                z=msg(torch.cat((a,b,edges),dim=-1))*links.unsqueeze(-1)
                pooled=z.sum(2)/links.sum(2).clamp(min=1).unsqueeze(-1)
            else:pooled=torch.zeros_like(h)
            h=update(torch.cat((h,pooled),dim=-1))*m
        mean=h.sum(1)/mask.sum(1).clamp(min=1).unsqueeze(-1)
        last=(h*nodes[:,:,14:15]).sum(1)
        return self.head(torch.cat((mean,last,tab[:,-2:]),dim=-1)).squeeze(-1)
