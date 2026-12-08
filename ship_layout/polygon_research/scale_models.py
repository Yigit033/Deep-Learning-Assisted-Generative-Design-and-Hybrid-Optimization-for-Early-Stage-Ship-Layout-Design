"""Pairwise linear / XGBoost / sparse-link graph ranking, variable graph sizes."""
import numpy as np
import torch
from torch import nn
from .scale_engine import NODE_DIM,EDGE_DIM,TAB_DIM

class ScaleGNN(nn.Module):
    def __init__(self,mode="graph",hidden=32):
        super().__init__()
        if mode not in ("graph","no_edges"):raise ValueError("graph mode")
        self.mode=mode;self.embed=nn.Linear(NODE_DIM,hidden)
        self.update=nn.ModuleList([nn.Sequential(nn.Linear(hidden*3+EDGE_DIM,hidden),nn.ReLU(),nn.Linear(hidden,hidden)) for _ in range(2)])
        self.head=nn.Sequential(nn.Linear(2*hidden+2,hidden),nn.ReLU(),nn.Linear(hidden,1))
    def forward(self,nodes,edges,mask,tab):
        m=mask.unsqueeze(-1);h=torch.relu(self.embed(nodes))*m
        n=h.shape[1];links=(mask[:,:,None]&mask[:,None,:])&~torch.eye(n,dtype=torch.bool,device=h.device)[None]
        links=links&((edges[...,0]>0)|(edges[...,1]>0))
        a=links.to(h.dtype);den=a.sum(-1,keepdim=True).clamp(min=1)
        for update in self.update:
            if self.mode=="graph":
                neigh=torch.bmm(a,h)/den
                weights=a*(edges[...,0]+edges[...,1]);weighted=torch.bmm(weights,h)/weights.sum(-1,keepdim=True).clamp(min=1)
                ep=(edges*a.unsqueeze(-1)).sum(2)/den
            else:neigh=torch.zeros_like(h);weighted=torch.zeros_like(h);ep=torch.zeros_like(edges[:,:,0])
            h=torch.relu(h+update(torch.cat((h,neigh,weighted,ep),-1)))*m
        pooled=h.sum(1)/mask.sum(1).clamp(min=1).unsqueeze(-1)
        last=(h*nodes[:,:,14:15]).sum(1)
        return self.head(torch.cat((pooled,last,tab[:,-2:]),-1)).squeeze(-1)

def tensors(features):
    t,n,e,m=zip(*features)
    return tuple(torch.from_numpy(np.stack(x)) for x in (n,e,m,t))

def predict(model,features):
    with torch.inference_mode():return model(*tensors(features)).numpy()

def pairs(d,indices):
    from itertools import combinations
    out=[]
    for g in np.unique(d["group"][indices]):
        ids=indices[d["group"][indices]==g]
        for a,b in combinations(ids,2):
            ya,yb=d["target"][a],d["target"][b]
            if abs(float(ya-yb))<=1e-7:continue
            out.append((a,b) if ya<yb else (b,a))
    if not out:raise ValueError("no informative pairs")
    return np.asarray(out,np.int64)

def train_graph(d,ps,mode,seed):
    torch.manual_seed(seed);rng=np.random.default_rng(seed);model=ScaleGNN(mode);opt=torch.optim.AdamW(model.parameters(),lr=.003,weight_decay=.001)
    model.train()
    for _ in range(10):
        for ix in np.array_split(rng.permutation(len(ps)),max(1,(len(ps)+127)//128)):
            a,b=ps[ix].T;ids=np.concatenate([a,b])
            t,n,e,m=(torch.from_numpy(d[k][ids]) for k in ("tab","nodes","edges","mask"))
            # Cut padding to actual batch size.
            cap=int(m.sum(1).max());v=model(n[:,:cap],e[:,:cap,:cap],m[:,:cap],t)
            loss=torch.nn.functional.softplus(v[:len(a)]-v[len(a):]).mean()
            opt.zero_grad();loss.backward();opt.step()
    return model.eval()
