"""Dependency-free convex/concave polygon intersections and spatial indexing."""
from __future__ import annotations
import math
from collections import defaultdict

EPS=1e-8
def hull(points):
    pp=sorted(set((float(x),float(z)) for x,z in points))
    def cross(o,a,b):return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
    if len(pp)<3:return pp
    lo=[];hi=[]
    for p in pp:
        while len(lo)>1 and cross(lo[-2],lo[-1],p)<=0:lo.pop()
        lo.append(p)
    for p in reversed(pp):
        while len(hi)>1 and cross(hi[-2],hi[-1],p)<=0:hi.pop()
        hi.append(p)
    return lo[:-1]+hi[:-1]

def bounds(poly):return min(p[0] for p in poly),min(p[1] for p in poly),max(p[0] for p in poly),max(p[1] for p in poly)
def boxes_touch(a,b):return not(a[2]<b[0]-EPS or b[2]<a[0]-EPS or a[3]<b[1]-EPS or b[3]<a[1]-EPS)
def inside(p,poly):
    x,z=p;answer=False
    for a,b in zip(poly,poly[1:]+poly[:1]):
        if (a[1]>z)!=(b[1]>z) and x<(b[0]-a[0])*(z-a[1])/(b[1]-a[1])+a[0]:answer=not answer
    return answer
def segment_intersects(a,b,c,d):
    def cross(p,q,r):return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    return boxes_touch((min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1])),(min(c[0],d[0]),min(c[1],d[1]),max(c[0],d[0]),max(c[1],d[1]))) and cross(a,b,c)*cross(a,b,d)<=EPS and cross(c,d,a)*cross(c,d,b)<=EPS
def overlap(a,b):
    if not boxes_touch(bounds(a),bounds(b)):return False
    if inside(a[0],b) or inside(b[0],a):return True
    return any(segment_intersects(p,q,r,s) for p,q in zip(a,a[1:]+a[:1]) for r,s in zip(b,b[1:]+b[:1]))
def transform(local,x,z,yaw):
    c,s=math.cos(yaw),math.sin(yaw)
    return [(x+u*c+v*s,z-u*s+v*c) for u,v in local]
def rectangle(length,width,margin=0.):
    w,l=width/2+margin,length/2+margin
    return [(-w,-l),(w,-l),(w,l),(-w,l)]
def circle(x,z,r,n=16):
    # Circumscribed polygon conservatively contains the entire rotation disc.
    rr=r/math.cos(math.pi/n)
    return [(x+rr*math.cos(2*math.pi*i/n),z+rr*math.sin(2*math.pi*i/n)) for i in range(n)]
def angle_difference(a,b):return (b-a+math.pi)%(2*math.pi)-math.pi
def swept(local,a,b,yaw):return hull(transform(local,a[0],a[1],yaw)+transform(local,b[0],b[1],yaw))

class SpatialIndex:
    def __init__(self,size=60.):
        self.size=size;self.cells=defaultdict(list);self.items=[]
        # Passive diagnostics only: never used by queries or admission.
        self.peak_items=0
    def keys(self,bbox):
        for x in range(math.floor(bbox[0]/self.size),math.floor(bbox[2]/self.size)+1):
            for z in range(math.floor(bbox[1]/self.size),math.floor(bbox[3]/self.size)+1):yield x,z
    def add(self,item):
        item['bbox']=bounds(item['polygon']);i=len(self.items);self.items.append(item)
        for key in self.keys(item['bbox']):self.cells[key].append(i)
        self.peak_items=max(self.peak_items,len(self.items))
    def query(self,poly):
        box=bounds(poly);seen=set()
        for key in self.keys(box):
            for i in self.cells.get(key,[]):
                if i in seen:continue
                seen.add(i);item=self.items[i]
                if boxes_touch(box,item['bbox']):yield item
    def blocked(self,poly,ignore=None):
        for item in self.query(poly):
            if item.get('owner')==ignore:continue
            if overlap(poly,item['polygon']):return True
        return False
