"""Turns the Muni feed + public map layers into one compact JSON blob for the page."""
import csv, json, math, collections, glob, sys
import numpy as np, shapefile
from shapely.geometry import shape, LineString, MultiLineString, Polygon, box, Point
from shapely.ops import unary_union
from shapely.strtree import STRtree
from geo import xy, enc, raw, DATA
G=str(DATA/'gtfs')+'/'; D=str(DATA)+'/'
rd=lambda f:csv.DictReader(open(G+f,encoding='utf-8-sig'))

# ---------- routes ----------
shp=collections.defaultdict(list)
for r in rd('shapes.txt'): shp[r['shape_id']].append((int(r['shape_pt_sequence']),*xy(float(r['shape_pt_lon']),float(r['shape_pt_lat']))))
def geom(s):
    p=[q[1:] for q in sorted(shp[s])]; o=[p[0]]
    for a in p[1:]:
        if math.dist(a,o[-1])>.5:o.append(a)
    return LineString(o)
trips=collections.defaultdict(collections.Counter); heads={}
for t in rd('trips.txt'): trips[t['route_id'],t['direction_id']][t['shape_id']]+=1; heads.setdefault(t['shape_id'],t['trip_headsign'])
dirs={(r['route_id'],r['direction_id']):r['direction'][0] for r in rd('directions.txt')}
routes={r['route_id']:r for r in rd('routes.txt')}

# ---------- stops: the fullest trip on each pattern ----------
import re
tshape={t['trip_id']:t['shape_id'] for t in rd('trips.txt')}
cnt=collections.Counter(); 
for q in rd('stop_times.txt'): cnt[q['trip_id']]+=1
full={}
for t,s_ in tshape.items():
    if cnt[t]>cnt.get(full.get(s_),0): full[s_]=t
want={t:s_ for s_,t in full.items()}; seq=collections.defaultdict(list)
for q in rd('stop_times.txt'):
    if q['trip_id'] in want: seq[want[q['trip_id']]].append((int(q['stop_sequence']),q['stop_id']))
stops={q['stop_id']:(re.sub(r'\s+',' ',q['stop_name'].replace('`',"'")).strip(),*xy(float(q['stop_lon']),float(q['stop_lat']))) for q in rd('stops.txt')}
FIX={'Judah/La Playa/Ocean Beach':'Ocean Beach','Wawona/46th Ave /SF Zoo':'SF Zoo','West Portal/Sloat/St Francis Circle':'St Francis Circle','Geneva Ave/Balboa Park BART':'Balboa Park','Balboa Park BART/Mezzanine Level':'Balboa Park','San Jose Ave/Glen Park Station':'Glen Park','22nd St Caltrain Station/Iowa':'22nd St Caltrain','20th Av/Stonestown Mall':'Stonestown','Concourse Dr at Acad of Sciences':'Academy of Sciences','Tea Garden Dr/DeYoung Museum':'de Young Museum','Golden Gate Bridge/Parking Lot':'Golden Gate Bridge','Great Hwy near Beach Chalet':'Beach Chalet','Lake Merced Blvd/SFSU':'SF State','Junipero Serra Blvd / S.F. Golf Club':'Golf Club','Mendell St/US Post Office':'Post Office','Laguna Honda Blvd/opp Forest Hill':'Forest Hill','Laguna Honda Blvd/Forest Hill Sta':'Forest Hill','Letterman Dr/Tides Bldg':'Letterman Dr','Halleck St/Army Headquarters':'Halleck St','Don Chee Way/Steuart St':'Steuart St','Golden Gate Br Tunnel/Merchant Rd':'Merchant Rd'}
def parts(n):
    if n in FIX: return [FIX[n]]
    m=re.match(r'(?:Metro )?(.+?) Station\b.*',n)
    if m and '&' not in n: return [m[1]]
    return [p.strip() for p in re.split(r'\s*[&/]\s*',n) if p.strip()]
NAMES={}; PICKED=[]
def tidy(n):                                          # fix typos and odd spellings in the feed
    for a,b in(('Fulton S t','Fulton St'),('Mission st','Mission St'),('Hward','Howard'),('GoeThe','Goethe'),('Mcallister','McAllister'),('Quintra','Quintara'),('Flosom','Folsom'),('Khalo','Kahlo'),('Amory','Armory'),('C. Chavez','Cesar Chavez'),('Street','St'),('Avenue H','AVE_H'),('Avenue','Ave'),('AVE_H','Avenue H'),('Third St','3rd St'),(' SE-FS',''),(' Southbound',''),('LAKE MERCED','Lake Merced'),('JOHN MUIR','John Muir'),(' Bart',' BART'),('USPO','Post Office'),('Parking Lot SW',''),('Evans Ave Opposite US Post Office','Post Office'),('Mendell St Opposite US Post Office','Post Office'),('Mason St - ',''),("O'Shaughnessy Blvd - SF ",''),('Market St Between 4th','Market St'),('Market St Between 5th & 4th St','Market St'),('Potrero Ave At SF General Hospital','SF General Hospital'),('V.A.','VA'),('St.','St'),('Rd.','Rd')):
        if a: n=n.replace(a,b)
    if n=='Ave B': n='Avenue B'
    return re.sub(r'\s*\((?!south).*?\)','',n).replace('Power St','Powers Ave').strip()
def pick(rid,d):
    """Main pattern = longest one that runs often; add real branches it misses."""
    c=trips[rid,d]
    if not c: return []
    n=sum(c.values()); cand=[s for s,k in c.items() if k/n>=.12]
    cand.sort(key=lambda s:-geom(s).length); out=[cand[0]]; u=geom(cand[0])
    for s in cand[1:]:
        extra=geom(s).difference(u.buffer(60)).length
        if extra>180:
            out.append(s); print(f'  branch {rid}/{d}: {s} {heads[s]} +{extra:.0f} m ({c[s]}/{n})'); u=unary_union([u,geom(s)])
    PICKED.extend(out)
    return out
def dens(l,step=12):
    n=max(2,int(l.length/step)); return [l.interpolate(i/n,normalized=True).coords[0] for i in range(n+1)]
def runs(flags):
    o=[];i=0
    while i<len(flags):
        j=i
        while j<len(flags) and flags[j]==flags[i]: j+=1
        o.append([flags[i],i,j]); i=j
    return o
def smooth(f,mins,step=12):
    for val,m in mins:
        for v,i,j in runs(f):
            tip=i==0 or j==len(f)
            if v==val and (j-i)*step<(30 if tip and not val else m) and (i>0 or j<len(f)): f[i:j]=[not val]*(j-i)   # keep the last leg of a turnaround
    return f
TH=38
def split(lines,other,mins):
    """cut each line into runs that are near / not near the other direction"""
    ob=other.buffer(TH) if other is not None and not other.is_empty else None
    res=[]
    for l in lines:
        p=dens(l)
        if ob is None: res.append((False,p)); continue
        from shapely.prepared import prep
        pb=prep(ob); f=smooth([pb.contains(Point(q)) for q in p],mins)
        for v,i,j in runs(f): res.append((v,p[max(0,i-1):j+1]))
    return res
def snap(p,other):
    """join the ends of a split run to the shared line"""
    if other is None or other.is_empty: return p
    o=list(p)
    for k in (0,-1):
        q=Point(p[k]); d=other.distance(q)
        if 1<d<TH+45:
            n=other.interpolate(other.project(q)).coords[0] if other.geom_type=='LineString' else min((g.interpolate(g.project(q)) for g in other.geoms),key=q.distance).coords[0]
            if k==0:o.insert(0,n)
            else:o.append(n)
    return o
def dedupe(ls):
    """drop parts of later lines that repeat earlier ones"""
    u=None;o=[]
    for l in ls:
        if u is None: o.append(l);u=l;continue
        d=l.difference(u.buffer(20)); 
        for g in getattr(d,'geoms',[d]):
            if g.length>120:
                c=list(g.coords); o.append(LineString(snap(c,u)))
        u=unary_union([u,l])
    return o
HEAD={'Bayview District - Hudson & Newhall':'Bayview','Balboa Park via S.F. State':'Balboa Park','California + Presidio Avenue':'Presidio Ave','S.F. Zoo':'SF Zoo','S.F. State University':'SF State','V. A. Hospital':'VA Hospital','Lands End - 48th Avenue':'Lands End','Bayview District':'Bayview','Civic Center Station':'Civic Center','UCSF Mission Bay':'Mission Bay','Glen Park BART':'Glen Park','Embarcadero Station':'Embarcadero','West Portal Station':'West Portal','Forest Hill Station':'Forest Hill','Caltrain Depot':'Caltrain','Caltrain/Ballpark':'Caltrain','Visitacion Valley Middle School':'Visitacion Valley','V. A. Hospital':'VA Hospital','Coit Tower':'Coit Tower','Alemany Blvd':'Alemany Blvd','Paul + Third Street':'Paul & 3rd St'}
def head(h):
    if h in HEAD:return HEAD[h]
    h=h.replace('`',"'").replace(' + ',' & ').replace(' and ',' & ')
    for a,b in(('Avenue','Ave'),(' Av ',' Ave '),('Street','St'),('Third','3rd'),('Fourth','4th'),('Sixth','6th'),('Ninth','9th')):h=h.replace(a,b)
    return h
VAR={'R':'Rapid','X':'Express','AX':'A Express','BX':'B Express'}
FAM={'1X':'1','5R':'5','8AX':'8','8BX':'8','9R':'9','90':'9','14R':'14','28R':'28','30X':'30','38R':'38','FBUS':'F','KBUS':'K','LOWL':'L','NBUS':'N','NOWL':'N','TBUS':'T'}
NAME={'F':'Market & Wharves','CA':'California Cable Car','PH':'Powell-Hyde Cable Car','PM':'Powell-Mason Cable Car','44':"O'Shaughnessy",'33':'Ashbury-18th Street','48':'Quintara-24th Street','91':'3rd Street-19th Avenue Owl','714':'BART Early Bird','18':'46th Avenue','28':'19th Avenue','M':'Ocean View','15':'Bayview Hunters Point Express'}
def vname(r,fam):
    if r in('LOWL','NOWL','90'):return 'Owl'
    if r.endswith('BUS'):return 'Bus'
    if r!=fam:return VAR[r[len(fam):]]
    return {'F':'Streetcar'}.get(r,'Train') if r in 'FJKLMNT' else 'Local'
fams=collections.OrderedDict(); allg={}; LINES_={}; RID={}
for rid,r in routes.items():
    fam=FAM.get(rid,rid)
    by={}
    for d in'01':
        k={'N':'I','S':'O'}.get(dirs.get((rid,d)),dirs.get((rid,d))) or ('O' if d=='0' else 'I')
        ps=pick(rid,d)
        if ps: assert k not in by,rid; by[k]=ps
    gO=[geom(s) for s in by.get('O',[])]; gI=[geom(s) for s in by.get('I',[])]
    def link(gs,to):                                   # close the layover gap: where one direction ends, the other begins
        o=[]
        for g in gs:
            c=list(g.coords); n=min((q.coords[0] for q in to),key=lambda p:math.dist(p,c[-1]),default=None)
            if n and 1<math.dist(n,c[-1])<170: c.append(n)
            o.append(LineString(c))
        return o
    O=dedupe(link(gO,gI)); I=dedupe(link(gI,gO))
    uO=unary_union(O) if O else None; uI=unary_union(I) if I else None
    M=[(False,140),(True,170)]
    so=split(O,uI,M)
    shared=[LineString(p) for v,p in so if v]; us=unary_union(shared) if shared else None
    si=split(I,us,M) if us is not None else [(False,dens(l)) for l in I]
    uIs=unary_union([LineString(p) for v,p in si if not v]) if any(not v for v,_ in si) else None
    rec={'b':[enc(l.coords) for l in shared],
         'o':[enc(snap(p,us)) for v,p in so if not v],
         'i':[enc(snap(p,us)) for v,p in si if not v]}
    # stops: snap onto the drawn line; merge the pair on either side of the street
    S={k:[x for i in dict.fromkeys(i for s in by.get(k,[]) for _,i in sorted(seq[s])) for x in [stops[i]]] for k in'OI'}
    freq=collections.Counter(p for k in'OI' for p in {(q,n) for q,(n,*_) in enumerate(S[k]) for n in map(tidy,parts(n))} for p in [p[1]])
    def short(n):
        p=[tidy(q) for q in parts(n)]
        if len(p)>1: p=[q for q in p if not re.search(r'Chinatown|Moscone Center|Union Square|Museum|City College|Japantown|Chase Center|Downtown',q)] or p
        if len(p)<2: return p[0]
        a=sorted(p,key=lambda q:freq[q])
        top=freq[a[-1]]; rest=[q for q in p if freq[q]<top]   # drop the street the line runs along
        return ' & '.join((rest or p)[:2])
    spl={k:[LineString(p) for v,p in q if not v] for k,q in(('O',so),('I',si))}
    got={'b':[],'o':[],'i':[]}
    for k in'OI':
        for n,x,y in S[k]:
            p=Point(x,y); n=short(n)
            c=[(g.distance(p)+(0 if t=='b' else 6),t,g) for t,gs in(('b',shared),(k.lower(),spl[k])) for g in gs]
            d,t,g=min(c,key=lambda q:q[0])
            if d>90: print('   far stop',rid,n,round(d))
            q=g.interpolate(g.project(p)).coords[0]
            if any((m==n and math.dist(q,e)<130) or math.dist(q,e)<25 for m,e in got[t]): continue
            got[t].append((n,q))
    rec['s']=[[raw([q for _,q in got[t]]),[NAMES.setdefault(n,len(NAMES)) for n,_ in got[t]]] for t in'boi']
    ends=[]
    for k in'OI':
        for s in by.get(k,[]):
            e=geom(s).coords[-1]
            if all(math.dist(e,q[1:])>300 for q in ends) or not ends: ends.append((head(heads[s]),*e))
    if len(ends)==1:                                  # one-way service: mark where it starts too
        p=geom((by.get('I') or by.get('O'))[0]).coords[0]
        st=min(rd('stops.txt'),key=lambda r:math.dist(p,xy(float(r['stop_lon']),float(r['stop_lat']))))
        ends.append((head(st['stop_name']),*p))
    rec['e']=[[h,round(x),round(y)] for h,x,y in ends]
    L=lambda q:sum(LineString(p).length for v,p in q if not v)
    print(f"{rid:5} {vname(rid,fam):10} O{max([g.length for g in O],default=0)/1000:5.1f}km splitO {L(so)/1000:4.1f} splitI {L(si)/1000:4.1f} runs {len(rec['b'])},{len(rec['o'])},{len(rec['i'])} | {' / '.join(e[0] for e in rec['e'])}")
    allg[rid]=unary_union(O+I); LINES_[rid]=O+I
    for q in by.values():
        for s_ in q: RID[s_]=rid
    fams.setdefault(fam,{'v':[]}); rec={'id':rid,'n':vname(rid,fam),**rec}
    if rid==fam:
        fams[fam]['v'].insert(0,rec); fams[fam]['n']=NAME.get(rid) or '-'.join(' '.join(w.capitalize() if not w[0].isdigit() else w.lower() for w in q.split()) for q in r['route_long_name'].split('-'))
    else: fams[fam]['v'].append(rec)

# ---------- streets: two stops in a row that share a street name lie on that street ----------
SUF=r' (St|Ave|Blvd|Way|Dr|Rd|Ln|Ct|Pl|Cir|Ter)$'
runs_=collections.defaultdict(list)
for sid in PICKED:
    if sid not in seq: continue
    g=geom(sid); p=np.array(dens(g,10)); at=0; prev=None; cur={}
    for _,i in sorted(seq[sid]):
        n,x,y=stops[i]
        hi=min(len(p),at+400); dd=np.hypot(p[at:hi,0]-x,p[at:hi,1]-y); j=at+int(dd.argmin())
        if dd.min()>60: prev=None; continue
        ps={tidy(q) for q in re.split(r'\s*[&/]\s*',n) if '&' in n or '/' in n}
        if prev and j>prev[0]:
            for q in ps&prev[1]:
                if (j-prev[0])*10<1.5*math.dist(p[j],p[prev[0]])+40:
                    L=runs_[q]
                    if L and L[-1][0]==sid and L[-1][2]==prev[0]: L[-1][2]=j
                    else: L.append([sid,prev[0],j])
        prev=(j,ps); at=j
# 'Holloway' and 'Holloway Ave' are the same street
for q in list(runs_):
    if not re.search(SUF,q):
        m=[k for k in runs_ if re.sub(SUF,'',k)==q and k!=q]
        if len(m)==1: runs_[m[0]]+=runs_.pop(q)
STREETS=[]
# every drawn stretch is matched to the city's street centerlines (nearest one running the same way)
def cased(n):
    n=re.sub(r'\b(TI|HP) ','',n)
    if re.search(r'RAMP|HWY 1 TO',n): return None
    n=n.replace(' TUNL',' TUNNEL')
    m=re.match(r'(I-\d+|HWY 101|HWY 1) (NORTH|SOUTH|EAST|WEST)BOUND$',n)
    if m: return m[1].replace('HWY 101','US 101').replace('HWY','Hwy')
    n=n.replace('BAY SHORE','BAYSHORE').replace('AVENUE OF THE PALMS','AVE OF THE PALMS')
    o=[]
    for w in n.split():
        w=re.sub(r'^0(?=\d)','',w); w=w.lower() if w[0].isdigit() else w.capitalize()
        w=re.sub(r"^(O'|Mc)(\w)",lambda m:m[1]+m[2].upper(),w); o.append(w)
    n=' '.join(o); return {'Embarcadero':'The Embarcadero','Oshaughnessy Blvd':"O'Shaughnessy Blvd",'Ofarrell St':"O'Farrell St",'Junipero Serra Blvd':'Junipero Serra Blvd'}.get(n,n)
SA=[];SB=[];SN=[]
for f in json.load(open(D+'streets.geojson'))['features']:
    q=f['properties']
    if not f['geometry'] or q.get('active') not in(True,'true') or q.get('layer','').startswith(('PAPER','PSEUDO')): continue
    n=cased(q.get('streetname') or '')
    if not n or 'Unnamed' in n: continue
    g=shape(f['geometry'])
    for l in getattr(g,'geoms',[g]):
        c=[xy(*p[:2]) for p in l.coords]
        for a,b in zip(c,c[1:]):
            if a!=b: SA.append(a);SB.append(b);SN.append(n)
SA=np.array(SA);SB=np.array(SB);SD=(SB-SA)/np.hypot(*(SB-SA).T)[:,None]
tree=STRtree([LineString([a,b]) for a,b in zip(SA,SB)])
found=collections.defaultdict(list); on=collections.defaultdict(set); miss=0;tot=0
import shapely
def match(l,rid):
    global miss,tot
    p=np.array(dens(l,10)); 
    if len(p)<4: return
    d=p[np.minimum(np.arange(len(p))+1,len(p)-1)]-p[np.maximum(np.arange(len(p))-1,0)]; d/=np.maximum(np.hypot(*d.T),1e-6)[:,None]
    I,J=tree.query(shapely.points(p),predicate='dwithin',distance=26)
    t=np.clip(((p[I]-SA[J])*SD[J]).sum(1),0,np.hypot(*(SB[J]-SA[J]).T)); e=np.hypot(*(SA[J]+SD[J]*t[:,None]-p[I]).T)
    cos=np.abs((d[I]*SD[J]).sum(1)); cost=e+50*(1-cos); cost[cos<.82]=99
    opts=[{} for _ in p]
    for i,j,c in zip(I,J,cost):
        if c<40: n=SN[j]; opts[i][n]=min(c,opts[i].get(n,99))
    # cheapest consistent naming along the line
    best={None:(0,None)};hist=[]
    for o in opts:
        o={**o,None:30}; m=min(best,key=lambda k:best[k][0]); new={}
        for n,c in o.items():
            stay=best[n][0] if n in best else 1e9; sw=best[m][0]+45
            new[n]=(stay+c,n) if stay<=sw else (sw+c,m)
        hist.append(new);best=new
    n=min(best,key=lambda k:best[k][0]);names=[]
    for h in reversed(hist): names.append(n);n=h[n][1]
    names.reverse()
    train=rid in 'JKLMNT'
    tot+=len(names);miss+=names.count(None)
    for n,a,b in runs(names):
        if n and (b-a)*10>=(150 if train else 40): found[n].append(LineString(p[max(0,a):b])) ; on[rid].add(n)
for rid,ls in LINES_.items():
    for l in ls: match(l,rid)
print('unnamed share',round(miss/tot,3))
def keepnew(ls,cover=None,first=0):
    keep=[]
    for l in sorted(ls,key=lambda l:-l.length):
        l=l.simplify(2); d=l if cover is None else l.difference(cover)
        new=[g for g in getattr(d,'geoms',[d]) if g.length>30]
        if new:
            keep+=new; b=unary_union([g.buffer(32,quad_segs=3) for g in new]); cover=b if cover is None else cover.union(b)
    return keep,cover
SOUTH=box(-9000,6330,9000,9000)                       # Daly City: outside the city's street data, so use stop names
for q in set(found)|set(runs_):
    ls,cover=keepnew(found.get(q,[]))
    if re.search(SUF,q) and q in runs_:
        ex=[g for i,a,b in runs_[q] if b>a for x in [LineString(dens(geom(i),10)[a:b+1]).intersection(SOUTH)] for g in getattr(x,'geoms',[x]) if g.length>60]
        more,_=keepnew(ex,cover); ls+=more
        for i,a,b in runs_[q]:
            if more and RID[i] and LineString(dens(geom(i),10)[a:b+1]).intersects(SOUTH): on[RID[i]].add(q)
    if ls: STREETS.append((sum(l.length for l in ls),q,ls))
STREETS.sort(key=lambda t:-t[0])
print(len(STREETS),'streets',[(q,round(T)) for T,q,_ in STREETS][:40],[(q,round(T)) for T,q,_ in STREETS][-60:])
for f in fams.values():
    for v in f['v']: v['t']=[i for i,(T,q,_) in enumerate(STREETS) if q in on[v['id']]]
print({k:[STREETS[i][1] for i in v['t']] for f in fams.values() for v in f['v'] for k in [v['id']] if k in('N','1','37','M','8BX','56')})
# ---------- colours: neighbours should differ ----------
COL={'F':'#1F5F45','J':'#A96614','K':'#437C93','L':'#942D83','M':'#008547','N':'#005B95','T':'#BF2B45','CA':'#8A5A2B','PH':'#8A5A2B','PM':'#8A5A2B'}
PAL=['#D6336C','#7B4FC9','#0E8F83','#4C9A2A','#C0392B','#3F51B5','#A0522D','#B5349B','#5B7083','#8A8D0F']
order=[f for f in fams if f not in COL]
near={f:unary_union([allg[v['id']] for v in fams[f]['v']]) for f in fams}
buf={f:near[f].buffer(150) for f in fams}
for f in sorted(order,key=lambda f:-near[f].length):
    cost={c:0 for c in PAL}
    for g,c in COL.items():
        if c in cost: cost[c]+=near[f].intersection(buf[g]).length+400
    COL[f]=min(PAL,key=lambda c:cost[c])
RAIL=list('FJKLMNT')+['CA','PH','PM']
num=lambda f:int(''.join(c for c in f if c.isdigit()))
keys=RAIL+sorted(order,key=num)
for f in fams.values(): f['v'].sort(key=lambda v:['Train','Streetcar','Local','Rapid','Express','A Express','B Express','Bus','Owl'].index(v['n']))
out=[{'id':f,'n':fams[f]['n'],'c':COL[f],'k':'s' if f=='F' else 'm' if f in'JKLMNT' else 'c' if f in RAIL else 'b','v':fams[f]['v']} for f in keys]

base=json.load(open('base.json'))   # land, parks and lakes: made by base_map.py
print(sum(len(q[1]) for f in out for v in f['v'] for q in v['s']),'stops',len(NAMES),'names',[n for n in NAMES if ' & ' in n][:40],max(NAMES,key=len))
json.dump({'lines':out,'names':list(NAMES),'streets':[[q,[enc(l.coords) for l in ls]] for T,q,ls in STREETS],**base},open(DATA/'data.json','w'),separators=(',',':'),ensure_ascii=False)
import os; print(len(out),'entries',sum(len(f['v']) for f in out),'lines',os.path.getsize(DATA/'data.json'),'bytes')
b=unary_union(list(allg.values())).bounds; print('bounds',[round(v) for v in b])
