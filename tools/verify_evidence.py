"""Read-only service check. Historical proofs never certify a scheduled collection."""
import os,json
from pathlib import Path
from record_evidence import rest

def feed_for_path(path,tech=False):
    mapping={'.github/workflows/pipeline.yml':'tech' if tech else 'robotics'}
    if not tech:
        mapping.update({'.github/workflows/sports-teams.yml':'teams','.github/workflows/sportsbook-scrape.yml':'sportsbook'})
    if path not in mapping:raise ValueError('Not a registered collector workflow')
    return mapping[path]


def main():
    env=os.environ
    if env['GITHUB_REF']!='refs/heads/master' or env['GITHUB_ACTIONS']!='true':raise ValueError('Hosted master only')
    tech=env['GITHUB_REPOSITORY'].endswith('/job-radar-tech')
    sizes={'tech':16,'teams':152,'sportsbook':24,'robotics':60}
    event=env['GITHUB_EVENT_NAME']
    prior=env.get('RECHECK','')
    evidence=event=='workflow_run' or bool(prior)
    if evidence:
        import subprocess
        rid=env['ORIGIN_RUN'] if event=='workflow_run' else prior
        if not rid.isdecimal():raise ValueError('Invalid run ID')
        metadata=json.loads(subprocess.check_output(['gh','api','repos/'+env['GITHUB_REPOSITORY']+'/actions/runs/'+rid]))
        if (metadata['head_branch']!='master' or metadata['event']!='workflow_dispatch'
            or metadata['head_repository']['full_name']!=env['GITHUB_REPOSITORY']
            or metadata['status']!='completed' or str(metadata['id'])!=rid):
            raise ValueError('Expected completed collector on this production branch')
        if event=='workflow_run' and str(metadata['run_attempt'])!=env['ORIGIN_ATTEMPT']:
            raise ValueError('Collector attempt changed. Recheck by ID.')
        feeds=[feed_for_path(metadata['path'],tech)]
        run='eq.'+rid+'.'+str(metadata['run_attempt'])
        origin_result=metadata['conclusion']
    elif event=='workflow_dispatch':
        feeds=['tech'] if tech else ['teams','sportsbook','robotics']
        run='like.proof-*'
    else:raise ValueError('invalid event')
    result={}
    for feed in feeds:
        rows=rest('job_employer_evidence',params={'select':'source,observed_at,collection,closure_authority,returned,changed','feed':'eq.'+feed,'run_id':run})
        unsafe=sum(r['closure_authority'] and (r['changed'] or not r['observed_at'] or r['collection'] not in ('empty','success')) for r in rows)
        ok=len(rows)==len({r['source'] for r in rows})==sizes[feed] and not unsafe
        result[feed]=dict(verified=ok,n=len(rows),expected=sizes[feed],unsafe=unsafe,
          held=sum(not r['closure_authority'] for r in rows),
          failed=sum(r['collection'] not in ('empty','success') for r in rows),
          rows=sum(r['returned'] for r in rows))
    doc={'origin':run,'mode':'prior proof read' if not evidence else 'collector readback','feeds':result}
    Path('verified-decisions.json').write_text(json.dumps(doc,indent=2))
    print(json.dumps(doc))
    if not all(r['verified'] for r in result.values()) or (evidence and origin_result!='success'):
        raise SystemExit('Missing, inconsistent or failed collector evidence')
if __name__=='__main__':main()
