"""Shared by the build scripts: map projection and compact path encoding."""
import math
from pathlib import Path
from shapely.geometry import LineString
DATA=Path(__file__).parent/'data'                   # downloads and working files, not committed
LON0,LAT0=-122.44,37.765; KX=111320*math.cos(math.radians(LAT0)); KY=110990
xy=lambda lon,lat:((lon-LON0)*KX,-(lat-LAT0)*KY)      # metres, y down
def enc(p,tol=4): return raw(LineString(p).simplify(tol).coords)
def raw(c):
    o='';px=py=0
    for x,y in c:
        x,y=round(x/2),round(y/2)                     # 2 m grid
        for v in(x-px,y-py):
            v=v<<1 if v>=0 else ~(v<<1)
            while v>=32:o+=chr((32|v&31)+63);v>>=5
            o+=chr(v+63)
        px,py=x,y
    return o
