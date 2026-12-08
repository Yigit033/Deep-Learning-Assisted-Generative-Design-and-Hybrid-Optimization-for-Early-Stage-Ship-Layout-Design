"""Versioned polygon partial-action features shared by training and online search.
The learned ranker never changes finite domains or hard conflict predicates.
"""
from itertools import product
from math import sin, cos, radians, pi
import numpy as np
from .advanced_polygon import Compiled

VERSION="polygon-action-v1"
MAX_ROOMS=8
NODE_NAMES=("area_ratio","perimeter_rel","compactness","bbox_fill","x_rel","y_rel","sin_angle","cos_angle","door_rel","access_rel","obstacle_distance_rel","boundary_distance_rel","remaining_fraction","assigned","last_action","domain_size_rel")
EDGE_NAMES=("incompatible_fraction","has_relation","min_cost_rel","mean_cost_rel")
NODE_DIM=len(NODE_NAMES)
EDGE_DIM=len(EDGE_NAMES)
TAB_DIM=3*NODE_DIM+2*EDGE_DIM+2

class Encoder:
    def __init__(self,c):
        if not isinstance(c,Compiled) or not 1<=len(c.rooms)<=MAX_ROOMS:
            raise ValueError("polygon feature contract supports 1..8 rooms")
        self.c=c; self.n=len(c.rooms); self.rel=set(c.relations)
        self.s1=max(1,sum(max((c.costs.get((a,b),0) for a,b in product(c.domains[i],c.domains[j])),default=0) for i,j in c.relations))
        self.s2=max(1,sum(max((c.access[a] for a in d),default=0) for d in c.domains))
        xmin,ymin,xmax,ymax=c.p.boundary.bounds
        w=xmax-xmin;h=ymax-ymin;scale=max(w,h)
        self.base=[]
        for a,v in enumerate(c.candidates):
            g=v.polygon;x,y=g.centroid.coords[0];l,b,r,t=g.bounds
            self.base.append(np.array([g.area/(w*h),g.length/scale,4*pi*g.area/g.length**2,g.area/((r-l)*(t-b)),
                (x-xmin)/w,(y-ymin)/h,sin(radians(v.pose.angle)),cos(radians(v.pose.angle)),v.door.length/scale,
                c.access[a]/self.s2, min(1,g.distance(c.p.obstacles)/scale) if not c.p.obstacles.is_empty else 1.,
                g.distance(c.p.boundary.boundary)/scale],dtype=np.float32))
    def scalar(self,q):return .5*(q[0]/self.s1+q[1]/self.s2)
    def conflict(self,a,b):return (min(a,b),max(a,b)) in self.c.conflicts
    def state(self,prefix):
        if len(prefix)>self.n or any(a not in self.c.domains[i] for i,a in enumerate(prefix)):
            raise ValueError("prefix outside domain")
        if any(self.conflict(a,b) for i,a in enumerate(prefix) for b in prefix[i+1:]):return None
        ds=[(prefix[i],) if i<len(prefix) else tuple(a for a in d if not any(self.conflict(a,b) for b in prefix))
            for i,d in enumerate(self.c.domains)]
        if not all(ds):return None
        pairs={};bound1=0;bound2=sum(min(self.c.access[a] for a in d) for d in ds)
        for i in range(self.n):
            for j in range(i+1,self.n):
                vals=[self.c.costs.get((a,b),0) for a,b in product(ds[i],ds[j]) if not self.conflict(a,b)]
                if not vals:return None
                related=(i,j) in self.rel
                if related:bound1+=min(vals)
                pairs[i,j]=(1-len(vals)/(len(ds[i])*len(ds[j])),float(related),min(vals)/self.s1,float(np.mean(vals))/self.s1)
        return ds,pairs,self.scalar((bound1,bound2))
    def encode(self,prefix,state=None):
        state=self.state(prefix) if state is None else state
        if state is None:raise ValueError("provably impossible partial state")
        ds,pairs,bound=state
        nodes=np.zeros((MAX_ROOMS,NODE_DIM),np.float32)
        edges=np.zeros((MAX_ROOMS,MAX_ROOMS,EDGE_DIM),np.float32)
        mask=np.arange(MAX_ROOMS)<self.n
        for i,d in enumerate(ds):
            nodes[i,:12]=np.mean([self.base[a] for a in d],axis=0)
            nodes[i,12:]=[len(d)/len(self.c.domains[i]),float(i<len(prefix)),float(i==len(prefix)-1),len(d)/max(map(len,self.c.domains))]
        for (i,j),v in pairs.items():edges[i,j]=edges[j,i]=v
        ep=np.array(list(pairs.values()),dtype=np.float32).reshape(-1,EDGE_DIM)
        agg=[ep.mean(0),ep.max(0)] if len(ep) else [np.zeros(EDGE_DIM),np.zeros(EDGE_DIM)]
        tab=np.concatenate([nodes[:self.n].mean(0),nodes[:self.n].max(0),nodes[len(prefix)-1] if prefix else np.zeros(NODE_DIM),*agg,[bound,len(prefix)/self.n]]).astype(np.float32)
        if not np.isfinite(tab).all() or not np.isfinite(nodes).all() or not np.isfinite(edges).all():raise ValueError("nonfinite feature")
        return tab,nodes,edges,mask
