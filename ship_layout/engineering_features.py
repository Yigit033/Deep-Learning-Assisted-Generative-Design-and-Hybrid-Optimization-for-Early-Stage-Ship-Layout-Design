"""Outcome-free engineering features shared by offline encoding and online ranking.

Versioned separately from the 26-field legacy model. No fitted parameters here.
"""
from math import isfinite
from .tabular_features import FEATURE_NAMES as BASE_NAMES,FeatureContext
from .engineering import contact_run
from .learning_data import graph_features
from .search import _domain

FEATURE_VERSION="engineering-aware-tabular-v2"
GRAPH_VERSION="engineering-aware-graph-v2"
EXTRA_NAMES=("deck_area_m2","grid_usable_fraction","corridor_width_m",
             "corridor_width_margin_m","access_endpoint_count","zone_required",
             "zone_usable_fraction","min_side_m","min_contact_m","max_path_m",
             "side_margin_m","contact_margin_m","path_margin_m","area_margin_m2",
             "zone_free_fraction_after_action","contact_to_requirement",
             "path_to_limit","remaining_same_zone_area_fraction")
FEATURE_NAMES=BASE_NAMES+EXTRA_NAMES
NODE_EXTRA_NAMES=("zone_required","zone_usable_fraction","min_side_m","min_contact_m",
                  "max_path_m","admitted_domain_fraction","minimum_area_to_usable",
                  "zone_free_fraction")
NODE_DIM=20+len(NODE_EXTRA_NAMES)
EDGE_DIM=4

class EngineeringEncoder:
    def __init__(self,contract,context=None,*,check=None):
        if getattr(contract,"circulation_network",None) is not None or contract.scenario.width*contract.scenario.height>2500 or len(contract.scenario.rooms)>20:
            raise ValueError("frozen engineering features not validated on expanded network scope")
        self.c=contract
        self.ctx=context if context is not None else FeatureContext(contract.scenario,contract.accepts)
        if self.ctx.s!=contract.scenario:
            raise ValueError("feature scenario mismatch")
        s=self.ctx.s
        # Check complete filtered domains once. Reject accidentally unfiltered or pruned context.
        self.domain_fractions={}
        evidence=getattr(self.ctx,"_domain_evidence",None)
        for r in s.rooms:
            if evidence is not None and self.ctx._domain_filter==contract.accepts:
                total,admitted=evidence[r.id]
                if tuple(self.ctx.domains[r.id])!=admitted:
                    raise ValueError("feature domain contract mismatch")
                self.domain_fractions[r.id]=len(admitted)/max(1,total)
                if check is not None:check()
                continue
            original=list(_domain(s,r,check))
            expected=set()
            for i,v in enumerate(original):
                if check is not None and i%64==0:check()
                if contract.accepts(v[0]):expected.add(v[0])
            if {v[0] for v in self.ctx.domains[r.id]}!=expected:
                raise ValueError("feature domain contract mismatch")
            self.domain_fractions[r.id]=len(expected)/max(1,len(original))
        self.usable=frozenset((x,y) for x in range(s.width) for y in range(s.height)
                              if (x,y) not in s.blocked and (x,y) not in s.corridor)
        self.zones={k:v&self.usable for k,v in contract.zone_cells.items()}
        from .metric_geometry import polygon
        x0,y0,x1,y1=polygon(contract.raw["circulation"]).bounds
        self.width=min(x1-x0,y1-y0)
        self.rooms={r.id:r for r in s.rooms}

    def zone(self,rid):
        z=self.c.spec["rooms"][rid]["zone"]
        return self.usable if z is None else self.zones[z]

    def vector(self,partial,target,candidate):
        s=self.ctx.s;c=self.c;d=s.delta_m
        # Existing implementation checks local legality and exact candidate membership.
        base=self.ctx.vector(partial,target,candidate)
        if not c.accepts(candidate):
            raise ValueError("candidate violates engineering contract")
        rule=c.spec["rooms"][target]
        z=self.zone(target); occupied={cell for p in tuple(partial)+(candidate,) for cell in p.cells()}
        side=min(candidate.w,candidate.h)*d
        contact=contact_run(s,candidate)
        path=c.nearest[candidate.access]*d
        area=candidate.w*candidate.h*d*d
        same_zone=sum(r.min_area_cells for r in s.rooms
                      if r.id not in {p.room_id for p in tuple(partial)+(candidate,)}
                      and c.spec["rooms"][r.id]["zone"]==rule["zone"])
        values=list(base)+[c.mapping["boundary_area_m2"],
            len(self.usable)/(s.width*s.height),self.width,
            self.width-c.spec["corridor_min_width_m"],len(s.exits),
            float(rule["zone"] is not None),len(z)/max(1,len(self.usable)),
            rule["min_side_m"],rule["min_contact_m"],rule["max_corridor_path_m"],
            side-rule["min_side_m"],contact-rule["min_contact_m"],rule["max_corridor_path_m"]-path,
            area-self.rooms[target].min_area_cells*d*d,
            len(z-occupied)/max(1,len(z)),contact/rule["min_contact_m"],
            path/rule["max_corridor_path_m"],same_zone/max(1,len(z))]
        if len(values)!=len(FEATURE_NAMES) or not all(isfinite(v) for v in values):
            raise RuntimeError("invalid engineering feature vector")
        return values

    def graph(self,partial,target,candidate,*,tabular=None):
        """JSON-native candidate graph; no Torch dependency for dataset audit."""
        s=self.ctx.s
        values=self.vector(partial,target,candidate) if tabular is None else tabular
        if len(values)!=len(FEATURE_NAMES) or not all(isfinite(v) for v in values):
            raise ValueError("invalid tabular graph context")
        base=graph_features(s,[(p,None,None) for p in partial],target)
        placed={p.room_id:p for p in partial}
        occupied={cell for p in tuple(partial)+(candidate,) for cell in p.cells()}
        action=[candidate.x/s.width,candidate.y/s.height,candidate.w/s.width,
                candidate.h/s.height,candidate.access[0]/s.width,candidate.access[1]/s.height]
        nodes=[]
        for i,(rid,x) in enumerate(zip(base["node_ids"],base["node_features"])):
            rule=self.c.spec["rooms"][rid];zone=self.zone(rid);p=placed.get(rid)
            distance=self.ctx.paths[candidate.access][p.access]/max(1,len(s.corridor)-1) if p else 0.
            nodes.append(x+(action if i==base["target_index"] else [0.]*6)+[distance,
                float(rule["zone"] is not None),len(zone)/max(1,len(self.usable)),
                rule["min_side_m"],rule["min_contact_m"],rule["max_corridor_path_m"],
                self.domain_fractions[rid],self.rooms[rid].min_area_cells/max(1,len(self.usable)),
                len(zone-occupied)/max(1,len(zone))])
        edges=[]
        for (a,b),x in zip(base["edges"],base["edge_features"]):
            za=self.c.spec["rooms"][base["node_ids"][a]]["zone"]
            zb=self.c.spec["rooms"][base["node_ids"][b]]["zone"]
            edges.append(x+[float(za is not None and za==zb)])
        if any(len(x)!=NODE_DIM or not all(isfinite(v) for v in x) for x in nodes) or any(len(x)!=EDGE_DIM for x in edges):
            raise RuntimeError("invalid graph features")
        return {"version":GRAPH_VERSION,"node_ids":base["node_ids"],"node_features":nodes,
                "edges":base["edges"],"edge_features":edges,"target_index":base["target_index"],
                "tabular":list(values)}

def pyg_data(graph):
    """Explicit conversion; old GNN checkpoint is incompatible by design."""
    import torch
    from torch_geometric.data import Data
    if graph["version"]!=GRAPH_VERSION:raise ValueError("graph version mismatch")
    x=torch.tensor(graph["node_features"],dtype=torch.float32).reshape(-1,NODE_DIM)
    edges=torch.tensor(graph["edges"],dtype=torch.long).reshape(-1,2).t().contiguous()
    attr=torch.tensor(graph["edge_features"],dtype=torch.float32).reshape(-1,EDGE_DIM)
    mask=torch.zeros(len(x),dtype=torch.bool);mask[graph["target_index"]]=True
    return Data(x=x,edge_index=edges,edge_attr=attr,target_mask=mask,
                tabular=torch.tensor([graph["tabular"]],dtype=torch.float32))
