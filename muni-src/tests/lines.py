"""Check that every line is drawn in one piece, and list ends that touch nothing.
A few loose ends are real: rush-hour lines like the 1X end on different streets each way."""
import json, math, sys
from pathlib import Path
from shapely.geometry import LineString, Point
def dec(s):
    o=[];i=0;p=[0,0]
    while i<len(s):
        for k in(0,1):
            r=sh=0
            while 1:
                b=ord(s[i])-63;i+=1;r|=(b&31)<<sh;sh+=5
                if b<32:break
            p[k]+=~(r>>1) if r&1 else r>>1
        o.append((p[0]*2,p[1]*2))
    return zip(*o)
h=(Path(__file__).parents[2]/'muni.html').read_text(); a=h.index('const DATA=')+11; d=json.loads(h[a:h.index(';\n</script>',a)])
bad=[];parts=0
for l in d['lines']:
    for v in l['v']:
        P=[LineString(list(zip(*dec(s)))) for k in'boi' for s in v[k]]
        P=[p for p in P if p.length>0]
        for i,p in enumerate(P):
            for e in(p.coords[0],p.coords[-1]):
                g=min((q.distance(Point(e)) for j,q in enumerate(P) if j!=i),default=0)
                t=min(math.dist(e,x[1:]) for x in v['e'])
                if g>5 and t>25: bad.append((v['id'],round(g),round(t)))
        # is it all one piece?
        seen={0};st=[0]
        while st:
            i=st.pop()
            for j in range(len(P)):
                if j not in seen and P[i].distance(P[j])<6: seen.add(j);st.append(j)
        if len(seen)<len(P): parts+=1;print(' pieces',v['id'],len(P)-len(seen))

print('loose ends:',bad); print('lines in more than one piece:',parts); sys.exit(parts>0)
