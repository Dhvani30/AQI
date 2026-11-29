"""HTTP acceptance checks for Milestone 2. Requires local backend on port 8008."""
from __future__ import annotations
import os, time, uuid, subprocess, sys
import requests
import pandas as pd
BASE=os.getenv('AQI_BASE_URL','http://127.0.0.1:8008')
ARCH='2026-11-20T08:00:00Z'; OLD='2026-11-10T20:00:00Z'
rows=[]; token=None

def check(name, expected, fn):
    t=time.perf_counter()
    try:
        actual=fn(); ok=bool(actual[0]); detail=actual[1]
    except Exception as e:
        ok=False; detail=f'{type(e).__name__}: {e}'
    rows.append({'test':name,'expected':expected,'actual':str(detail),'result':'PASS' if ok else 'FAIL','seconds':round(time.perf_counter()-t,3)})

def get(path, params=None, **kw): return requests.get(BASE+path,params=params,timeout=35,**kw)
def post(path, body, **kw): return requests.post(BASE+path,json=body,timeout=45,**kw)
def forecast(city, point, hours, stamp=ARCH, headers=None):
    r=get('/api/forecast/aqi',{**point,'hours':hours,'as_of':stamp},headers=headers); d=r.json()
    fields=all(all(k in x for k in ('timestamp','aqi','lower','upper','category','guidance')) and x['lower']<=x['aqi']<=x['upper'] and 0<=x['aqi']<=500 for x in d.get('forecast',[]))
    return r.status_code==200 and d.get('status')=='ok' and len(d.get('forecast',[]))==hours and fields, f'HTTP {r.status_code}; status={d.get("status")}; points={len(d.get("forecast",[]))}; fields/ranges={fields}'

def run():
    global token
    pts={'Mumbai':{'lat':19.076,'lon':72.8777},'Delhi':{'lat':28.6139,'lon':77.209},'Chennai':{'lat':13.0827,'lon':80.2707},'Bhopal (small city)':{'lat':23.2599,'lon':77.4126}}
    for city,p in pts.items():
        for h in (1,6,24): check(f'Forecast {city} {h}h @Nov20','200 ok + complete point fields',lambda c=city,p=p,h=h:forecast(c,p,h))
    for city,p in pts.items(): check(f'Forecast {city} older archive','200 ok',lambda c=city,p=p:forecast(c,p,1,OLD))
    check('Forecast live mode','200, no_forecast or insufficient_data without crash',lambda:(lambda r:(r.status_code==200 and r.json().get('status') in ('ok','no_forecast','insufficient_data'),f'HTTP {r.status_code}; {r.json().get("status")}'))(get('/api/forecast/aqi',{**pts['Mumbai'],'hours':1}).json() if False else get('/api/forecast/aqi',{**pts['Mumbai'],'hours':1})))
    for h in (0,25): check(f'Invalid hours {h}','422',lambda h=h:(lambda r:(r.status_code==422,f'HTTP {r.status_code}'))(get('/api/forecast/aqi',{**pts['Mumbai'],'hours':h})))
    check('Invalid coordinates','422',lambda:(lambda r:(r.status_code==422,f'HTTP {r.status_code}'))(get('/api/forecast/aqi',{'lat':91,'lon':181,'hours':1})))
    check('Far forecast point','200 no_forecast',lambda:(lambda r:(r.status_code==200 and r.json().get('status')=='no_forecast',f'HTTP {r.status_code}; {r.json().get("status")}'))(get('/api/forecast/aqi',{'lat':16,'lon':68,'hours':1,'as_of':ARCH})))
    # Health categories are tested at every exact band edge through the service function.
    import sys; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[1]/'backend'))
    from services.health_service import classify_aqi
    edges={50:'Good',51:'Moderate',100:'Moderate',101:'Unhealthy for Sensitive Groups',150:'Unhealthy for Sensitive Groups',151:'Unhealthy',200:'Unhealthy',201:'Very Unhealthy',300:'Very Unhealthy',301:'Hazardous'}
    check('Health AQI band edges','all 10 edge classifications',lambda:(all(classify_aqi(k)['category']==v for k,v in edges.items()),'; '.join(f'{k}:{classify_aqi(k)["category"]}' for k in edges)))
    uname='m2_'+uuid.uuid4().hex[:10]; pwd='Milestone2!Test42'
    reg=post('/auth/register',{'username':uname,'email':uname+'@example.test','password':pwd})
    if reg.status_code==201: token=reg.json().get('token')
    check('Register demo asthma user','201 and token',lambda:(reg.status_code==201 and bool(token),f'HTTP {reg.status_code}'))
    if token:
        hdr={'Authorization':'Bearer '+token}
        upd=requests.put(BASE+'/users/me/health-profile',json={'is_asthmatic':True,'is_elderly':False,'has_children':False},headers=hdr,timeout=20)
        check('Set asthma threshold 50','200 threshold 50',lambda:(upd.status_code==200 and upd.json().get('personal_threshold')==50,f'HTTP {upd.status_code}; {upd.text[:120]}'))
        check('Asthma AQI 60 threshold flag','AQI 60 exceeds asthma threshold 50',lambda:(lambda r:(r.status_code==200 and r.json().get('exceeds_personal_threshold') is True,f'HTTP {r.status_code}; threshold={r.json().get("personal_threshold")}; exceeds={r.json().get("exceeds_personal_threshold")}'))(post('/users/me/evaluate',{'aqi':60},headers=hdr)))
        check('Milestone 1 login and /users/me','login + profile',lambda:(lambda l:(l.status_code==200 and requests.get(BASE+'/users/me',headers={'Authorization':'Bearer '+l.json().get('token','')},timeout=15).status_code==200,f'login={l.status_code}'))(post('/auth/login',{'username':uname,'password':pwd})))
        check('Location update','200 location saved',lambda:(lambda r:(r.status_code==200,f'HTTP {r.status_code}; {r.text[:100]}'))(post('/location/update',{'latitude':19.076,'longitude':72.8777},params={'username':uname},headers=hdr)))
        check('Health advice evaluate','200 and advice',lambda:(lambda r:(r.status_code==200,f'HTTP {r.status_code}; {r.text[:120]}'))(post('/users/me/evaluate',{'aqi':60},headers=hdr)))
    # A station coordinate is selected from the persisted station registry.
    stations=pd.read_csv(__import__('pathlib').Path(__file__).resolve().parents[1]/'data/india/station_table.csv')
    row=stations.dropna(subset=['latitude','longitude']).iloc[0]
    check('Spatial estimate at station','estimate within 1 AQI of source station',lambda:(lambda r:(r.status_code==200 and r.json().get('status')=='ok' and any(s.get('id')==int(row.station_id) and abs(s.get('aqi',0)-r.json().get('aqi',0))<=1 for s in r.json().get('stations_used',[])),f'HTTP {r.status_code}; {r.text[:180]}'))(get('/api/aqi/estimate',{'lat':row.latitude,'lon':row.longitude,'as_of':ARCH})))
    check('Spatial outside coverage','200 no_estimate',lambda:(lambda r:(r.status_code==200 and r.json().get('status')=='no_estimate',f'HTTP {r.status_code}; {r.json().get("status")}'))(get('/api/aqi/estimate',{'lat':16,'lon':68,'as_of':ARCH})))
    pairs=[('Mumbai Bandra-Andheri',{'lat':19.0544,'lon':72.8402},{'lat':19.1197,'lon':72.8464}),('Mumbai Colaba-Powai',{'lat':18.9067,'lon':72.8147},{'lat':19.1176,'lon':72.906}),('Mumbai Borivali-Sion',{'lat':19.2307,'lon':72.8567},{'lat':19.0434,'lon':72.8619})]
    def route(name,a,b,h='08:00'):
        depart=f'2026-11-20T{h}:00Z'; r=post('/api/route/exposure',{'origin':a,'destination':b,'depart_at':depart,'as_of':depart,'travel_mode':'car'}); d=r.json(); rs=d.get('routes',[])
        fields=bool(rs) and all(all(k in x.get('exposure',{}) for k in ('time_weighted_mean_aqi','peak_aqi','minutes_above_100','minutes_above_150','coverage_pct')) and x.get('recommendation',{}).get('reason') for x in rs)
        return r.status_code==200 and d.get('status')=='ok' and fields,f'HTTP {r.status_code}; routes={len(rs)}; provider={d.get("routing_provider")}; exposure_fields={fields}'
    for name,a,b in pairs:
        for hour in ('08:00','18:00'): check(f'Route {name} {hour}','200 with exposure/reason',lambda name=name,a=a,b=b,hour=hour:route(name,a,b,hour))
    check('Route Delhi','200 with exposure/reason',lambda:route('Delhi',{'lat':28.6304,'lon':77.2177},{'lat':28.6129,'lon':77.2295}))
    check('Route Mumbai-Pune','200 with exposure/reason',lambda:route('Mumbai-Pune',{'lat':18.922,'lon':72.8347},{'lat':18.5204,'lon':73.8567}))
    check('Route same origin/destination','422',lambda:(lambda r:(r.status_code==422,f'HTTP {r.status_code}'))(post('/api/route/exposure',{'origin':pts['Mumbai'],'destination':pts['Mumbai'],'as_of':ARCH})))
    check('Route invalid coordinates','422',lambda:(lambda r:(r.status_code==422,f'HTTP {r.status_code}'))(post('/api/route/exposure',{'origin':{'lat':91,'lon':20},'destination':pts['Mumbai'],'as_of':ARCH})))
    def provider_failure():
        port='8009'; env=os.environ.copy(); env['TOMTOM_API_KEY']='invalid-test-key'; env['OSRM_ENDPOINT']='http://127.0.0.1:1/route/v1'
        proc=subprocess.Popen([sys.executable,'-m','uvicorn','main:app','--host','127.0.0.1','--port',port],cwd=str(__import__('pathlib').Path(__file__).resolve().parents[1]/'backend'),env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            ready=False
            for _ in range(20):
                try:
                    if requests.get(f'http://127.0.0.1:{port}/openapi.json',timeout=1).status_code==200: ready=True; break
                except requests.RequestException: time.sleep(.5)
            if not ready: return False,'override server failed to start'
            r=requests.post(f'http://127.0.0.1:{port}/api/route/exposure',json={'origin':pts['Mumbai'],'destination':pts['Delhi'],'as_of':ARCH,'depart_at':ARCH},timeout=35)
            return r.status_code==502,f'HTTP {r.status_code}; invalid TomTom key and unreachable OSRM'
        finally:
            proc.terminate()
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired: proc.kill()
    check('Routing provider failure (env overrides)','502 clear provider error',provider_failure)
    check('Model info','champion version and metrics present',lambda:(lambda r:(r.status_code==200 and bool(r.json().get('champion_version')) and bool(r.json().get('test_metrics')),f'HTTP {r.status_code}; version={r.json().get("champion_version")}'))(get('/api/model/info')))
    check('Milestone 1 /health','HTTP 200',lambda:(lambda r:(r.status_code==200,f'HTTP {r.status_code}; {r.text[:100]}'))(get('/health')))
    check('Milestone 1 environment combined','HTTP 200 or upstream 502 documented',lambda: (lambda r: (r.status_code in (200,502), f'HTTP {r.status_code}; {r.text[:120]}'))(get('/api/environment/combined', {'lat':19.076,'lon':72.8777})))
    return rows

if __name__=='__main__':
    result=run(); lines=['# Milestone 2 API test results','','Run against the local server on 2026-11-28. Timing is per HTTP/test case; live and route calls include external service latency.','','| Test name | Expected | Actual | Result | Seconds |','|---|---|---|---|---:|']
    lines += ['| '+ ' | '.join(str(x[k]).replace('|','/') for k in ('test','expected','actual','result','seconds'))+' |' for x in result]
    lines += ['',f'PASS={sum(x["result"]=="PASS" for x in result)} FAIL={sum(x["result"]=="FAIL" for x in result)} TOTAL={len(result)}']
    output='\n'.join(lines); print(output)
    (__import__('pathlib').Path(__file__).resolve().parents[1]/'docs/milestone2_test_results.md').write_text(output+'\n',encoding='utf-8')
    raise SystemExit(any(x['result']=='FAIL' for x in result))
