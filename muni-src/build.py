"""Build ../muni.html from the newest Muni schedule feed.
    python3 build.py            download fresh data, then build
    python3 build.py --cached   build from what's already in data/"""
import base64, csv, datetime, json, re, subprocess, sys, zipfile
from pathlib import Path
here=Path(__file__).parent.resolve(); D=here/'data'; G=D/'gtfs'; G.mkdir(parents=True,exist_ok=True); page=here.parent/'muni.html'
def get(url,name):
    if '--cached' in sys.argv and (D/name).exists(): return
    subprocess.run(['curl','-fsSL','-m','300','-o',D/name,url],check=True)
get('https://muni-gtfs.apps.sfmta.com/data/muni_gtfs-current.zip','gtfs.zip')
get('https://data.sfgov.org/resource/3psu-pn9h.geojson?$limit=50000','streets.geojson')
z=zipfile.ZipFile(D/'gtfs.zip')
for n in ('routes','trips','shapes','stops','stop_times','calendar','directions'): (G/f'{n}.txt').write_bytes(z.read(n+'.txt'))
subprocess.run([sys.executable,'build_data.py'],cwd=here,check=True,stdout=open(D/'build.log','w'))

cal=list(csv.DictReader(open(G/'calendar.txt',encoding='utf-8-sig')))
day=lambda s:datetime.datetime.strptime(s,'%Y%m%d').strftime('%B %-d, %Y')
start,end=min(c['start_date'] for c in cal),max(c['end_date'] for c in cal)
b64=lambda f:base64.b64encode((here/'fonts'/f).read_bytes()).decode()
data=(D/'data.json').read_text().replace('</','<\\/').replace(',{"id"',',\n{"id"')
t=(here/'template.html').read_text()
for k,v in {'/*F500*/':b64('lexend-500.woff2'),'/*F700*/':b64('lexend-700.woff2'),'/*DATES*/':f'{day(start)} to {day(end)}','/*DATA*/':data}.items():
    assert t.count(k)==1,k; t=t.replace(k,v)

def versions(html):
    a=html.index('const DATA=')+11; return {v['id']:v for l in json.loads(html[a:html.index(';\n</script>',a)])['lines'] for v in l['v']}
old=versions(page.read_text()) if page.exists() else {}; new=versions(t); same=page.exists() and page.read_text()==t
page.write_text(t)
print('schedule dates:',day(start),'to',day(end)); print('new lines:',sorted(set(new)-set(old))); print('gone:',sorted(set(old)-set(new)))
print('path or stops changed:',[k for k in new if k in old and any(new[k][x]!=old[k][x] for x in 'bois')]); print('muni.html is','unchanged' if same else 'updated')
