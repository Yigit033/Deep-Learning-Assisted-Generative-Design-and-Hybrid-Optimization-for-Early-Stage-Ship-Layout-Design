"""Quality metrics with fixed scenario-derived reference points."""
from itertools import combinations
from .search import dominates
from .validator import objectives


def reference_point(s):
    # Strictly worse than the analytical upper bound for any valid score.
    return (1+sum(w for _,_,w in s.relations)*(len(s.corridor)-1),
            1+s.width*s.height)


def hypervolume2(scores,ref):
    """Exact integer area of dominated rectangles for two minimized objectives."""
    if len(ref)!=2 or min(ref)<=0:
        raise ValueError("invalid reference point")
    pts=set(tuple(p) for p in scores)
    if any(len(p)!=2 or any(type(x) is not int or x<0 or x>=r for x,r in zip(p,ref)) for p in pts):
        raise ValueError("score outside reference bounds")
    frontier=sorted(p for p in pts if not any(dominates(q,p) for q in pts))
    area=0
    y=ref[1]
    for a,b in frontier:
        area+=(ref[0]-a)*(y-b)
        y=b
    return area


def archive_metrics(s,archive):
    layouts=[]
    scores=[]
    for score,layout in archive:
        if objectives(s,layout)!=score:
            raise RuntimeError("archive objective mismatch")
        scores.append(score)
        layouts.append({p.room_id:(p.x,p.y,p.w,p.h,p.access) for p in layout})
    if len(set(scores))!=len(scores) or any(dominates(a,b) for a in scores for b in scores):
        raise RuntimeError("archive is not a deduplicated frontier")
    ref=reference_point(s)
    hv=hypervolume2(scores,ref)/(ref[0]*ref[1])
    # Only representatives retained by objective vector, not full layout diversity.
    distances=[sum(a[k]!=b[k] for k in a)/len(a) for a,b in combinations(layouts,2)]
    return {"has_feasible":bool(scores),"archive_size":len(scores),
            "normalized_hypervolume":hv,"reference_point":list(ref),
            "representative_diversity":sum(distances)/len(distances) if distances else None,
            "best_access_raw":min((p[0] for p in scores),default=None),
            "best_gap_raw":min((p[1] for p in scores),default=None)}
