"""Read-only service check. Historical proofs never certify a scheduled collection."""
import os,json
from pathlib import Path
from record_evidence import rest

def main():
    env=os.environ
    if env['GITHUB_REF']!='refs/heads/master' or env['GITHUB_ACTIONS']!='true':raise ValueError('Hosted master only')
    tech=env['GITHUB_REPOSITORY'].endswith('/job-radar-tech')
    workflows={'job-radar-pipeline':'tech' if tech else 'robotics','sports-teams-jobs':'teams','sportsbook-scrape':'sportsbook'}
    sizes={'tech':16,'teams':152,'sportsbook':24,'robotics':60}
    event=env['GITHUB_EVENT_NAME']
    if event=='workflow_run':
        feeds=[workflows[env['ORIGIN_WORKFLOW']]]
        run='eq.'+env['ORIGIN_RUN']+'.'+env['ORIGIN_ATTEMPT']
    elif event=='workflow_dispatch':
        feeds=['tech'] if tech else ['teams','sportsbook','robotics']
        run='like.proof-*'
    else: raise ValueError('invalid event')
    result={}
    for feed in feeds:
        rows=rest('job_employer_evidence',params={'select':'source,observed_at,collection,closure_authority,returned,changed','feed':'eq.'+feed,'run_id':run})
        unsafe=sum(r['closure_authority'] and (r['changed'] or not r['observed_at'] or r['collection'] not in ('empty','success')) for r in rows)
        ok=len(rows)==len({r['source'] for r in rows})==sizes[feed] and not unsafe
        result[feed]=dict(verified=ok,n=len(rows),expected=sizes[feed],unsafe=unsafe,
          held=sum(not r['closure_authority'] for r in rows),
          failed=sum(r['collection'] not in ('empty','success') for r in rows),
          rows=sum(r['returned'] for r in rows))
    doc={'origin':run,'mode':'prior proof read' if event=='workflow_dispatch' else 'collector readback','feeds':result}
    Path('verified-decisions.json').write_text(json.dumps(doc,indent=2))
    print(json.dumps(doc))
    if not all(r['verified'] for r in result.values()) or (event=='workflow_run' and env['ORIGIN_RESULT']!='success'):
        raise SystemExit('Missing, inconsistent or failed collector evidence')
if __name__=='__main__':main()
