"""Compact user journey against the running local API; writes markdown evidence."""
from __future__ import annotations
import os, uuid, time
from pathlib import Path
import requests
BASE=os.getenv('AQI_BASE_URL','http://127.0.0.1:8008'); OUT=Path(__file__).resolve().parents[1]/'docs/milestone2_e2e_results.md'
steps=[]
def call(name, fn):
    t=time.perf_counter()
    try:
        code, summary, passed=fn(); steps.append((name,code,summary,'PASS' if passed else 'FAIL',round(time.perf_counter()-t,2)))
    except Exception as exc: steps.append((name,'ERR',f'{type(exc).__name__}: {exc}','FAIL',round(time.perf_counter()-t,2)))
def main():
    username='e2e_'+uuid.uuid4().hex[:8]; password='E2eMilestone2!'; token={}
    def register():
        r=requests.post(BASE+'/auth/register',json={'username':username,'email':username+'@example.test','password':password},timeout=15); token['v']=r.json().get('token'); return r.status_code,f'account created HTTP {r.status_code}',r.status_code==201
    call('1. User account / login',register)
    hdr=lambda:{'Authorization':'Bearer '+token['v']}
    def location():
        r=requests.post(BASE+'/location/update',params={'username':username},headers=hdr(),json={'latitude':19.076,'longitude':72.8777},timeout=15); return r.status_code,r.text[:160],r.status_code==200
    call('2. Location save (Mumbai)',location)
    def forecast():
        r=requests.get(BASE+'/api/forecast/aqi',params={'lat':19.076,'lon':72.8777,'hours':6,'as_of':'2026-11-20T08:00:00Z'},timeout=40); d=r.json(); return r.status_code,f"status={d.get('status')} version={d.get('model_version')} first={d.get('forecast',[{}])[0].get('aqi')}",r.status_code==200 and d.get('status')=='ok'
    call('3. Archive forecast',forecast)
    def advice():
        requests.put(BASE+'/users/me/health-profile',headers=hdr(),json={'is_asthmatic':True,'is_elderly':False,'has_children':False},timeout=15)
        r=requests.post(BASE+'/users/me/evaluate',headers=hdr(),json={'aqi':60},timeout=15); d=r.json(); return r.status_code,f"category={d.get('category')} threshold={d.get('personal_threshold')} exceeds={d.get('exceeds_personal_threshold')}",r.status_code==200 and d.get('exceeds_personal_threshold') is True
    call('4. Health advice for asthma profile',advice)
    def spatial():
        r=requests.get(BASE+'/api/aqi/estimate',params={'lat':19.076,'lon':72.8777,'as_of':'2026-11-20T08:00:00Z'},timeout=40); d=r.json(); return r.status_code,f"status={d.get('status')} AQI={d.get('aqi')} method={d.get('method')}",r.status_code==200 and d.get('status')=='ok'
    call('5. Observed spatial estimate',spatial)
    def route():
        p={'lat':19.0544,'lon':72.8402}; q={'lat':19.1197,'lon':72.8464}; stamp='2026-11-20T08:00:00Z'
        r=requests.post(BASE+'/api/route/exposure',json={'origin':p,'destination':q,'depart_at':stamp,'as_of':stamp},timeout=50); d=r.json(); first=(d.get('routes') or [{}])[0]; return r.status_code,f"status={d.get('status')} provider={first.get('routing_provider')} mean_AQI={first.get('exposure',{}).get('time_weighted_mean_aqi')} recommendation={d.get('recommendation',{}).get('route_id')}",r.status_code==200 and d.get('status')=='ok'
    call('6. Route comparison',route)
    def model():
        r=requests.get(BASE+'/api/model/info',timeout=15); d=r.json(); return r.status_code,f"champion={d.get('champion_version')} training_date={d.get('training_date')}",r.status_code==200 and bool(d.get('test_metrics'))
    call('7. Model version and metrics',model)
    OUT.parent.mkdir(exist_ok=True,parents=True)
    text=['# Milestone 2 end-to-end results','','Calls were made sequentially against the local FastAPI server. Each step is marked from the HTTP response and expected fields.','','| Step | HTTP | Key result | Status | Seconds |','|---|---:|---|---|---:|']
    text += ['| '+' | '.join(map(str,row))+' |' for row in steps]
    text += ['',f"Overall: **{'PASS' if all(r[3]=='PASS' for r in steps) else 'FAIL'}** ({sum(r[3]=='PASS' for r in steps)}/{len(steps)} steps)."]
    OUT.write_text('\n'.join(text)+'\n',encoding='utf-8'); print('\n'.join(text)); return any(r[3]=='FAIL' for r in steps)
if __name__=='__main__': raise SystemExit(main())
