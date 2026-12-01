#!/usr/bin/env python3
import json, os, time, urllib.parse, urllib.request
from datetime import datetime, date, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from collections import defaultdict

ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/'data'; DATA.mkdir(exist_ok=True)
BASE='https://api.energy-charts.info/v2'; TZ=ZoneInfo('Europe/Vienna'); PAUSE=32
HEAD={'User-Agent':'AT-Strommarkt-Dashboard/1.0'}

GEN_MAP={
 'hydro_run_of_river':'laufwasser','hydro_water_reservoir':'speicher','hydro_pumped_storage':'pumpspeicher',
 'wind_onshore':'wind','solar':'pv','biomass':'biomasse','fossil_gas':'gas',
 'fossil_hard_coal':'kohle_oel','fossil_brown_coal_lignite':'kohle_oel','fossil_oil':'kohle_oel',
 'others':'sonstige','load':'verbrauch','cross_border_electricity_trading':'nettoimport'
}
RENEW={'laufwasser','speicher','pumpspeicher','wind','pv','biomasse'}

class Client:
 def __init__(self): self.last={}
 def get(self, endpoint, **params):
  elapsed=time.time()-self.last.get(endpoint,0)
  if elapsed<PAUSE: time.sleep(PAUSE-elapsed)
  url=f"{BASE}/{endpoint}?"+urllib.parse.urlencode(params)
  for attempt in range(6):
   try:
    with urllib.request.urlopen(urllib.request.Request(url,headers=HEAD),timeout=120) as r:
     self.last[endpoint]=time.time(); return json.load(r)
   except urllib.error.HTTPError as e:
    if e.code!=429 or attempt==5: raise
    time.sleep(int(e.headers.get('Retry-After','35'))+2)

def rows(payload):
 # v2 canonical row format, plus defensive conversion for possible column format
 if isinstance(payload.get('data'),list): return payload['data']
 ts=payload.get('timestamps') or payload.get('unix_seconds') or []
 out=[]
 for i,t in enumerate(ts):
  r={'timestamp':t}
  for s in payload.get('series',[]):
   vals=s.get('values',[]); r[s.get('id') or s.get('name')]=vals[i] if i<len(vals) else None
  out.append(r)
 return out

def iso_local(v):
 if isinstance(v,(int,float)): return datetime.fromtimestamp(v,TZ).isoformat()
 d=datetime.fromisoformat(str(v).replace('Z','+00:00'))
 if d.tzinfo is None: d=d.replace(tzinfo=timezone.utc)
 return d.astimezone(TZ).isoformat()

def fetch_gen(c,start,end):
 p=c.get('public_power',country='at',start=start,end=end)
 rr=[]
 for r in rows(p):
  x={'t':iso_local(r['timestamp'])}
  for k,v in r.items():
   if k=='timestamp' or v is None: continue
   nk=GEN_MAP.get(k)
   if nk: x[nk]=x.get(nk,0)+float(v)
  rr.append(x)
 return rr

def fetch_price(c,start,end,bzn='AT'):
 p=c.get('price',bzn=bzn,start=start,end=end)
 rr=[]
 for r in rows(p):
  val=r.get('price')
  if val is None:
   vals=[v for k,v in r.items() if k!='timestamp' and isinstance(v,(int,float))]; val=vals[0] if vals else None
  if val is not None: rr.append({'t':iso_local(r['timestamp']),'preis':float(val)})
 return rr

def fetch_forecasts(c,start,end):
 out={}
 for prod,types in [('load',['day-ahead']),('wind_onshore',['day-ahead','intraday']),('solar',['day-ahead','intraday'])]:
  for typ in types:
   try:
    p=c.get('public_power_forecast',country='at',production_type=prod,forecast_type=typ,start=start,end=end)
    out[f'{prod}_{typ}']=[{'t':iso_local(r['timestamp']),'mw':next((float(v) for k,v in r.items() if k!='timestamp' and isinstance(v,(int,float))),None)} for r in rows(p)]
   except Exception as e: print('Forecast warning',prod,typ,e)
 return out

def complete_day_count(day):
 d=datetime.fromisoformat(day).replace(tzinfo=TZ); n=d+timedelta(days=1)
 return int((n.astimezone(timezone.utc)-d.astimezone(timezone.utc)).total_seconds()/900)

def gen_daily(qh):
 g=defaultdict(list)
 for r in qh:g[r['t'][:10]].append(r)
 out=[]
 for d,rs in sorted(g.items()):
  if len(rs)!=complete_day_count(d): continue
  z={'date':d}
  for k in set().union(*(r.keys() for r in rs))-{'t'}:
   vals=[r.get(k) for r in rs if isinstance(r.get(k),(int,float))]
   if len(vals)==len(rs): z[k]=round(sum(vals)*.25/1000,5)
  z['erzeugung']=round(sum(z.get(k,0) for k in ['laufwasser','speicher','pumpspeicher','wind','pv','biomasse','gas','kohle_oel','sonstige'] if z.get(k,0)>0),5)
  z['erneuerbar']=round(sum(max(0,z.get(k,0)) for k in RENEW),5)
  out.append(z)
 return out

def price_daily(qh):
 g=defaultdict(list)
 for r in qh:g[r['t'][:10]].append(r['preis'])
 return [{'date':d,'preis_avg':round(sum(v)/len(v),3),'preis_min':round(min(v),3),'preis_max':round(max(v),3)} for d,v in sorted(g.items()) if len(v)>=92]

def load(name):
 p=DATA/name
 try:return json.loads(p.read_text())
 except:return []
def save(name,obj): (DATA/name).write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':')))
def merge(old,new,key):
 d={x[key]:x for x in old}; d.update({x[key]:x for x in new}); return [d[k] for k in sorted(d)]

def blocks(start,end,days=180):
 s=date.fromisoformat(start); e=date.fromisoformat(end)
 while s<=e:
  x=min(e,s+timedelta(days=days-1)); yield s.isoformat(),x.isoformat(); s=x+timedelta(days=1)

def main():
 c=Client(); today=datetime.now(TZ).date(); hist_start=date(2015,1,1); price_start=date(2014,1,1)
 oldg=load('gen_daily.json'); oldp=load('price_daily.json')
 gs=(date.fromisoformat(oldg[-1]['date'])-timedelta(days=10) if oldg else hist_start)
 ps=(date.fromisoformat(oldp[-1]['date'])-timedelta(days=10) if oldp else price_start)
 allg=[]
 for a,b in blocks(gs.isoformat(),today.isoformat()): allg+=fetch_gen(c,a,b)
 allp=[]
 # Price zone split: historical DE-AT-LU through 2018-09-30; AT afterwards
 if ps<=date(2018,9,30):
  for a,b in blocks(ps.isoformat(),min(today,date(2018,9,30)).isoformat()): allp+=fetch_price(c,a,b,'DE-AT-LU')
  ps=date(2018,10,1)
 if ps<=today:
  for a,b in blocks(ps.isoformat(),today.isoformat()): allp+=fetch_price(c,a,b,'AT')
 gd=merge(oldg,gen_daily(allg),'date'); pd=merge(oldp,price_daily(allp),'date')
 save('gen_daily.json',gd); save('price_daily.json',pd)
 start7=today-timedelta(days=7); endp=today+timedelta(days=1)
 gq=fetch_gen(c,start7.isoformat(),today.isoformat()); pq=[]
 for zone,a,b in [('AT',max(date(2018,10,1),today-timedelta(days=8)),endp)]: pq+=fetch_price(c,a.isoformat(),b.isoformat(),zone)
 save('gen_qh.json',gq); save('price_qh.json',pq); save('forecast_qh.json',fetch_forecasts(c,today.isoformat(),endp.isoformat()))
 save('meta.json',{'updated_at':datetime.now(TZ).isoformat(),'generation_until':gd[-1]['date'] if gd else None,'price_until':pd[-1]['date'] if pd else None,'timezone':'Europe/Vienna'})
 print('OK',len(gd),len(pd),len(gq),len(pq))
if __name__=='__main__': main()
