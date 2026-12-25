"""Production-only Supabase administration for bounded safety receipts."""
from datetime import datetime,timezone
from pathlib import Path
import os, json, sys, time, re
import requests
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from jobradar.workday_cooldown import active,record
from jobradar.iso_time import read_timestamp

def rest(table,data=None,params=None):
    base=os.environ['SUPABASE_URL'].rstrip('/')
    if base!='https://alxgteasytezekyunyjk.supabase.co':raise ValueError('Wrong jobs project')
    key=os.environ['SUPABASE_SERVICE_ROLE_KEY']
    r=requests.request('GET' if data is None else 'POST',base+'/rest/v1/'+table,
          params=params,json=data,timeout=25,allow_redirects=False,headers={'apikey':key,'Prefer':'resolution=merge-duplicates,return=minimal'})
    if not 200<=r.status_code<300:raise RuntimeError('evidence request HTTP '+str(r.status_code))
    return r.json() if data is None else None

def to_rows(checks,feed,run_id):
    rows=[]
    for source,e in checks.items():
        ok=e.get('provider_complete') is True
        n=e['collected']
        state=('success' if n else 'empty') if ok else 'error'
        if e.get('collection') in ('empty_unverified','blocked','timeout','error'):state=e['collection']
        if not ok and not n and e.get('empty_unverified'):state='empty_unverified'
        times=[p.get('observed_at') for p in e.get('pages',[]) if p.get('observed_at')]
        rows.append(dict(feed=feed,run_id=run_id,source=source,observed_at=e.get('checked_at') or max(times,default=None),
            collection=state,returned=n,employer_verified=e.get('verified') is True,
            closure_authority=e.get('closure_authority') is True,changed=e.get('changed') is True,evidence=e))
    return rows

def persist(root):
    for host,e in active(root).items():
        rest('rpc/defer_job_host',dict(p_host=host,p_until=datetime.fromtimestamp(e['until'],timezone.utc).isoformat(),p_reason=e['reason']))

def main():
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/master':raise SystemExit('master hosted runner only')
    work=Path(os.environ['GITHUB_WORKSPACE'])
    root=work/'.job-retry';root.mkdir(exist_ok=True)
    os.environ['JOBRADAR_RETRY_DIR']=str(root)
    mode,feed=sys.argv[1:3]
    if mode in ('prepare','deadlines','refusals'):
        items=rest('job_host_cooldowns',params={'select':'host,reason,retry_not_before','retry_not_before':'gt.'+datetime.now(timezone.utc).isoformat()})
        prior=[dict(host=e['host'],reason=e['reason'],until=read_timestamp(e['retry_not_before']).timestamp()) for e in items]
        (root/'previous.json').write_text(json.dumps(prior))
        if mode=='deadlines':
            allowed={r['host'] for r in json.loads((work/'runtime/verification/full-browser-catalog.json').read_text())}
            value={e['host']:e['until'] for e in prior if e['host'] in allowed}
            with open(os.environ['GITHUB_OUTPUT'],'a') as f:
                print('deferred='+json.dumps(value,separators=(',',':')),file=f)
            print('Deferred Workday hosts:',len(value))
            return
        if mode=='refusals' and not list((work/'.workday-proof').rglob('report.json')):
            raise RuntimeError('Missing Workday report')
        # If the scoped cloud browser saw a refusal, avoid a second request to the same host.
        for path in (work/'.workday-proof').rglob('report.json'):
            doc=json.loads(path.read_text(encoding='utf-8-sig'))
            for e in doc.get('sources',[]):
                if e.get('failure_class') in ('access_challenge','access_refused'):
                    record(e['host'],e.get('retry_after'),e['failure_class'])
        if mode=='refusals':
            persist(root)
            return
        with open(os.environ['GITHUB_ENV'],'a') as f:
            print('JOBRADAR_RETRY_DIR='+str(root),file=f)
            print('JOBRADAR_EVIDENCE_FILE='+str(work/'.job-evidence.json'),file=f)
        print('Cooldowns restored:',len(active(root)))
        return
    if mode!='store':raise ValueError(mode)
    persist(root)
    p=work/'.job-evidence.json'
    if not p.is_file():raise RuntimeError('Missing evidence. No successful source claims.')
    run=os.environ['GITHUB_RUN_ID']+'.'+os.environ['GITHUB_RUN_ATTEMPT']
    records=to_rows(json.loads(p.read_text()),feed,run)
    if not records:raise ValueError('empty source manifest')
    for i in range(0,len(records),40):
        rest('job_employer_evidence',records[i:i+40],params={'on_conflict':'feed,run_id,source'})
    got=rest('job_employer_evidence',params={'select':'source,closure_authority','feed':'eq.'+feed,'run_id':'eq.'+run})
    if {r['source']:r['closure_authority'] for r in got}!={r['source']:r['closure_authority'] for r in records}:raise RuntimeError('Receipt readback mismatch')
    print('Verified employer decisions:',len(records),'held:',sum(not r['closure_authority'] for r in got))
if __name__=='__main__':main()
