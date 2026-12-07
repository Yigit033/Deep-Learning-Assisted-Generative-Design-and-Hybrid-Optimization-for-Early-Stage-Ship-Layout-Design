"""Versioned, outcome-free mixed room/corridor graph. No legacy checkpoint reuse."""
from math import isfinite
from .engineering import contact_run
from .advanced import compatible

VERSION="network-room-segment-v1"
NAMES=("deck_width_m","deck_length_y_m","room_count","segment_count","join_count","endpoint_count",
       "hall_fraction","blocked_fraction","segment_min_width_m","width_margin_m","placed_fraction",
       "occupied_fraction","target_area_fraction","candidate_x","candidate_y","candidate_w","candidate_h",
       "candidate_access_x","candidate_access_y","contact_ratio","path_ratio","zone_free_fraction",
       "zone_demand_fraction","incremental_weighted_path","partial_bbox_gap","access_segment_fraction")
NODE_DIM=22
EDGE_DIM=7

class NetworkEncoder:
    def __init__(self,c,ctx):
        if c.circulation_network is None or ctx.s!=c.scenario or ctx._domain_filter!=c.accepts:
            raise ValueError("matching network contract and admitted context required")
        self.c=c;self.ctx=ctx;self.s=c.scenario
        self.segments=c.circulation_network["segments_m"]
        self.links=c.circulation_network["links"]
        self.ids=[r.id for r in self.s.rooms];self.rooms={r.id:r for r in self.s.rooms}
        self.area=self.s.width*self.s.height
        self.usable=frozenset((x,y) for x in range(self.s.width) for y in range(self.s.height)
                              if (x,y) not in self.s.corridor and (x,y) not in self.s.blocked)
        self.zones={k:v&self.usable for k,v in c.zone_cells.items()}
        ox,oy=c.mapping["origin_m"];d=self.s.delta_m
        self.segment_cells={a:tuple(i for i,(x,y,X,Y) in enumerate(self.segments)
                                   if x<=ox+(a[0]+.5)*d<X and y<=oy+(a[1]+.5)*d<Y) for a in self.s.corridor}
        if any(not v for v in self.segment_cells.values()):raise ValueError("corridor cell lacks segment")
    def zone(self,rid):
        z=self.c.spec["rooms"][rid]["zone"]
        return self.usable if z is None else self.zones[z]
    def encode(self,partial,target,p,*,graph=True,check=lambda:None):
        check();s=self.s;c=self.c;d=s.delta_m
        fixed={q.room_id:q for q in partial}
        if p.room_id!=target or target in fixed or len(fixed)!=len(partial) or p not in self.ctx.by_p:
            raise ValueError("invalid network candidate")
        if any(q not in self.ctx.by_p for q in partial):raise ValueError("invalid prefix")
        if not self.ctx.legal(self.ctx.by_p[p],[self.ctx.by_p[q] for q in partial]):raise ValueError("incompatible action")
        placed={**fixed,target:p};occupied={a for q in placed.values() for a in q.cells()}
        z=self.zone(target);rule=c.spec["rooms"][target]
        norm=max(1,len(s.corridor)-1)
        def path(a,b):return self.ctx.paths[a][b]/norm
        inc=sum(self.ctx.weights.get(tuple(sorted((target,rid))),0)*path(p.access,q.access)
                for rid,q in fixed.items() if self.ctx.weights.get(tuple(sorted((target,rid))),0))/self.ctx.total_weight
        gap=(max(q.x+q.w for q in placed.values())-min(q.x for q in placed.values()))*(max(q.y+q.h for q in placed.values())-min(q.y for q in placed.values()))-len(occupied)
        same=sum(r.min_area_cells for r in s.rooms if r.id not in placed and c.spec["rooms"][r.id]["zone"]==rule["zone"])
        minimum=c.circulation_network["minimum_segment_width_m"]
        x=[s.width*d,s.height*d,len(s.rooms),len(self.segments),len(self.links),len(s.exits),
           len(s.corridor)/self.area,len(s.blocked)/self.area,minimum,minimum-c.spec["corridor_min_width_m"],
           len(partial)/len(s.rooms),len(occupied)/self.area,self.rooms[target].min_area_cells/self.area,
           p.x/s.width,p.y/s.height,p.w/s.width,p.h/s.height,p.access[0]/s.width,p.access[1]/s.height,
           contact_run(s,p)/rule["min_contact_m"],c.nearest[p.access]*d/rule["max_corridor_path_m"],
           len(z-occupied)/max(1,len(z)),same/max(1,len(z)),inc,gap/self.area,len(self.segment_cells[p.access])/len(self.segments)]
        if len(x)!=len(NAMES) or not all(isfinite(v) for v in x):raise RuntimeError("invalid network vector")
        if not graph:return x
        nodes=[];edges=[];attrs=[];idx={rid:i for i,rid in enumerate(self.ids)}
        for rid in self.ids:
            check();r=self.rooms[rid];q=placed.get(rid);rr=c.spec["rooms"][rid];zone=self.zone(rid)
            nodes.append([1.,0.,float(rid==target),float(q is not None),r.min_area_cells/self.area,
                          min(w for w,h in r.shapes)/s.width,max(w for w,h in r.shapes)/s.width,
                          min(h for w,h in r.shapes)/s.height,max(h for w,h in r.shapes)/s.height,
                          q.x/s.width if q else 0.,q.y/s.height if q else 0.,q.w/s.width if q else 0.,q.h/s.height if q else 0.,
                          q.access[0]/s.width if q else 0.,q.access[1]/s.height if q else 0.,
                          rr["min_side_m"],rr["min_contact_m"],rr["max_corridor_path_m"],
                          len(zone-occupied)/max(1,len(zone)),path(p.access,q.access) if q else 0.,0.,0.])
        ox,oy=c.mapping["origin_m"]
        for i,(a,b,A,B) in enumerate(self.segments):
            count=sum(i in v for v in self.segment_cells.values())
            exits=sum(i in self.segment_cells[e] for e in s.exits)
            nodes.append([0.,1.,0.,0.,count/self.area,0.,0.,0.,0.,(a-ox)/(s.width*d),(b-oy)/(s.height*d),
                          (A-a)/(s.width*d),(B-b)/(s.height*d),0.,0.,min(A-a,B-b),0.,0.,0.,0.,
                          exits/max(1,len(s.exits)),sum(i in pair for pair in self.links)/max(1,len(self.segments)-1)])
        def edge(a,b,v):
            edges.extend([[a,b],[b,a]]);attrs.extend([v,list(v)])
        for a,b in sorted(set(self.ctx.weights)|s.required|s.forbidden):
            samezone=c.spec["rooms"][a]["zone"] is not None and c.spec["rooms"][a]["zone"]==c.spec["rooms"][b]["zone"]
            edge(idx[a],idx[b],[1.,0.,0.,self.ctx.weights.get((a,b),0)/self.ctx.total_weight,float((a,b) in s.required),float((a,b) in s.forbidden),float(samezone)])
        for a,b in self.links:edge(len(self.ids)+a,len(self.ids)+b,[0.,1.,0.,0.,0.,0.,0.])
        for rid,q in placed.items():
            for i in self.segment_cells[q.access]:edge(idx[rid],len(self.ids)+i,[0.,0.,1.,0.,0.,0.,0.])
        if any(len(v)!=NODE_DIM or not all(isfinite(a) for a in v) for v in nodes):raise RuntimeError("invalid nodes")
        return {"version":VERSION,"tabular":x,"nodes":nodes,"edges":edges,"edge_attr":attrs,"target":idx[target]}

def tensor(g):
    import torch
    from torch_geometric.data import Data
    if g["version"]!=VERSION:raise ValueError("network feature version mismatch")
    x=torch.tensor(g["nodes"],dtype=torch.float32).reshape(-1,NODE_DIM)
    e=torch.tensor(g["edges"],dtype=torch.long).reshape(-1,2).t().contiguous()
    a=torch.tensor(g["edge_attr"],dtype=torch.float32).reshape(-1,EDGE_DIM)
    mask=torch.zeros(len(x),dtype=torch.bool);mask[g["target"]]=True
    t=torch.tensor([g["tabular"]],dtype=torch.float32)
    if not all(torch.isfinite(v).all() for v in (x,a,t)):raise ValueError("nonfinite network tensor")
    return Data(x=x,edge_index=e,edge_attr=a,target_mask=mask,tabular=t)
