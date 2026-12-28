"""Rebuild base.json (land, parks, lakes). Rarely needed: coastlines don't change with the bus schedule.
Needs data.sfgov.org, data.sf.gov and www2.census.gov."""
import json, glob, subprocess, zipfile
import shapefile
from shapely.geometry import shape, Polygon, box
from shapely.ops import unary_union
from geo import xy, enc, DATA
D=str(DATA)+'/'; DATA.mkdir(exist_ok=True)
def get(url,name):
    if not (DATA/name).exists(): subprocess.run(['curl','-fsSL','-m','300','-o',DATA/name,url],check=True)
get('https://data.sfgov.org/resource/gtr9-ntp6.geojson?$limit=2000','parks.geojson')
get('https://data.sfgov.org/resource/j2bu-swwd.geojson?$limit=200','nb_j2bu-swwd.geojson')      # neighborhoods, for the Presidio
for folder,f in [('AREAWATER',f'tl_2024_{c}_areawater') for c in ('06075','06081','06041','06001')]+[('AREALM','tl_2024_06_arealm')]:
    get(f'https://www2.census.gov/geo/tiger/TIGER2024/{folder}/{f}.zip',f+'.zip')
    if not (DATA/f).exists(): zipfile.ZipFile(DATA/(f+'.zip')).extractall(DATA/f)

# ---------- base map ----------
B=box(-122.62,37.60,-122.24,37.93); water=[]
for c in('06075','06081','06041','06001'):
    for s in shapefile.Reader(glob.glob(D+f'tl_2024_{c}_areawater/*.shp')[0][:-4]).shapes():
        g=shape(s.__geo_interface__)
        if g.intersects(B): water.append(g.buffer(0))
# open ocean past the 3-mile limit isn't in the county files; land is everything not water here
land=B.difference(unary_union(water).buffer(.00003))
def proj(g):
    f=lambda r:[xy(*c[:2]) for c in r.coords]
    ps=getattr(g,'geoms',[g]); return unary_union([Polygon(f(p.exterior),[f(h) for h in p.interiors]).buffer(0) for p in ps if p.geom_type=='Polygon'])
def rings(g,tol,amin):
    o=[]
    for p in getattr(g,'geoms',[g]):
        if p.area<amin: continue
        p=p.simplify(tol)
        for p in getattr(p,'geoms',[p]):
            o.append(enc(p.exterior.coords,1))
            o+= [enc(h.coords,1) for h in p.interiors if Polygon(h).area>amin/3]
    return o
land=proj(land); land=land.buffer(12).buffer(-24).buffer(12)
parks=[]
alm=shapefile.Reader(D+'tl_2024_06_arealm/tl_2024_06_arealm')
for s in alm.shapeRecords():
    n=s.record.as_dict()['FULLNAME']; b=s.shape.bbox
    if n=='Golden Gate Park' and b[2]-b[0]>.03: ggp=proj(shape(s.shape.__geo_interface__)); parks.append(ggp)
for f in json.load(open(D+'nb_j2bu-swwd.geojson'))['features']:
    if f['geometry'] and list(f['properties'].values())[0]=='Presidio' or f['geometry'] and 'Presidio' in f['properties'].values(): pres=proj(shape(f['geometry'])).intersection(land); parks.append(pres)
seen={}
for f in json.load(open(D+'parks.geojson'))['features']:
    if not f['geometry']: continue
    n=f['properties'].get('property_name','') ; g=proj(shape(f['geometry'])).intersection(land)
    if n.startswith(('Sharp','Camp M','Yacht')) or g.is_empty: continue
    seen[n]=g
    if g.area>9000: parks.append(g)
pk=unary_union([p.buffer(9) for p in parks]).buffer(-9)
lakes=[]
for s in shapefile.Reader(D+'tl_2024_06075_areawater/tl_2024_06075_areawater').shapeRecords():
    if s.record.as_dict()['FULLNAME'] in('Lk Merced','Stow Lk','Spreckels Lk'): lakes.append(proj(shape(s.shape.__geo_interface__)))
base={'land':rings(land,14,9000),'park':rings(pk,7,8000),'lake':rings(unary_union(lakes),8,5000)}
print({k:(len(v),sum(map(len,v))) for k,v in base.items()})
json.dump(base,open('base.json','w'),separators=(',',':'))
