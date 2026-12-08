"""Rebuild geometry and validate emitted path certificates without search/roadmap code.
Shares GEOS predicates, not a second geometry library; does not prove shortest path.
"""
from math import hypot,isfinite
from itertools import combinations
from shapely.geometry import shape,Point,LineString
from shapely.affinity import affine_transform
from math import cos,sin,radians
from shapely.ops import unary_union

TOL=1e-8

def audit(project,layout,cert):
    def require(v,msg):
        if not v:raise ValueError(msg)
    def close(a,b):return Point(a).distance(Point(b))<=TOL
    def safe(g,a,b,r):
        line=Point(a) if tuple(a)==tuple(b) else LineString([a,b]);return g.covers(line) and line.distance(g.boundary)>=r-TOL
    def path_length(path):return sum(hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(path,path[1:]))
    try:
        require(project['source_kind']=='declared_synthetic_research' and project['version']=='polygon-access-pilot-v2','source gate')
        spec=project['access'];r=spec['clearance_radius_m'];w=spec['min_door_width_m'];limit=spec['max_door_to_access_m'];require(all(type(x) in (int,float) and isfinite(x) and x>0 for x in (r,w,limit)),'parameters')
        boundary=shape(project['boundary']);corr=shape(project['corridor']);ex=unary_union([shape(v) for v in project['exclusions']]);rooms={};doors={};entries={}
        require(boundary.is_valid and corr.is_valid and corr.geom_type=='Polygon' and boundary.covers(corr) and ex.intersection(corr).area<=TOL,'corridor')
        require(set(layout)=={v['id'] for v in project['rooms']}==set(cert['access']),'room coverage')
        for v in project['rooms']:
            k=v['id'];pose=layout[k];x,y,angle=pose;require(tuple(pose) in {tuple(p)+(0,) if len(p)==2 else tuple(p) for p in v['poses']},'pose outside domain')
            t=radians(angle);matrix=[cos(t),-sin(t),sin(t),cos(t),x,y];g=affine_transform(shape(v['shape']),matrix);d=affine_transform(shape(v['door']),matrix)
            require(g.is_valid and g.area+TOL>=v['min_area_m2'] and boundary.buffer(TOL).covers(g) and g.intersection(corr).area<=TOL and g.intersection(ex).area<=TOL,'room geometry')
            require(len(d.coords)==2 and d.length+TOL>=max(w,2*r) and g.boundary.buffer(TOL).covers(d) and corr.boundary.buffer(TOL).covers(d),'door geometry')
            row=cert['access'][k];path=row['path'];require(len(path)>=2,'path length');mid=d.interpolate(.5,normalized=True);m=(mid.x,mid.y);a=path[1];i=row['room_anchor'];require(close(path[0],m) and close(path[-1],spec['access_points'][row['endpoint']]),'access endpoints')
            require(safe(g,i,i,r) and safe(corr,a,a,r) and safe(g.union(corr),i,a,r),'portal clearance')
            # Entry anchors must be on the door normal, opposite sides, fixed approach length.
            dx,dy=d.coords[1][0]-d.coords[0][0],d.coords[1][1]-d.coords[0][1]
            require(abs((a[0]-m[0])*dx+(a[1]-m[1])*dy)<=TOL*max(1,d.length) and close(i,(2*m[0]-a[0],2*m[1]-a[1])) and abs(Point(m).distance(Point(a))-(r+1e-6))<=TOL,'portal normal')
            require(all(safe(corr,p,q,r) for p,q in zip(path[1:],path[2:])),'access path crosses wall or clearance')
            require(abs(path_length(path)-row['length_m'])<=TOL and row['length_m']<=limit+TOL,'access distance')
            rooms[k]=g;doors[k]=m;entries[k]=a
        require(all(a.intersection(b).area<=TOL for a,b in combinations(rooms.values(),2)),'room overlap')
        require(len(cert['relations'])==len(project['relations']),'relations missing');score=0.
        for (a,b,w),row in zip(project['relations'],cert['relations']):
            p=row['path'];require((row['a'],row['b'],row['weight'])==(a,b,w) and len(p)>=3,'relation identity')
            require(close(p[0],doors[a]) and close(p[-1],doors[b]) and close(p[1],entries[a]) and close(p[-2],entries[b]),'relation endpoints')
            require(all(safe(corr,x,y,r) for x,y in zip(p[1:-1],p[2:-1])),'relation path crosses wall or clearance')
            require(abs(path_length(p)-row['length_m'])<=TOL,'relation distance');score+=w*row['length_m']
        return {'pass':True,'weighted_door_route_m':score}
    except (ValueError,KeyError,TypeError,IndexError,ArithmeticError) as e:return {'pass':False,'reason':str(e)}
