"""Hosted, no-write inventory reconciliation. No credentials, publishers or senders."""
import json
import os
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jobradar.employer import observe, verify, host, summary


def records(feed, only=None):
    if feed == 'teams':
        sys.path.insert(0, str(ROOT / 'sports_teams'))
        import live_refresh as teams
        sources = teams.build_sources(SimpleNamespace(ROOT=ROOT/'sports_teams'))
        if only:
            sources = {k:sources[k] for k in only}
        def read(item):
            key, config = item
            r = teams.fetch_source(config)
            return key, r['rows'], r['status'], r.get('confirmed_empty', False)
        with ThreadPoolExecutor(max_workers=teams.MAX_WORKERS) as pool:
            yield from pool.map(read, sources.items())
    elif feed == 'sportsbook':
        sys.path.insert(0, str(ROOT / 'sportsbook/scripts'))
        import scrape
        result = scrape.scrape_all(timeout_seconds=220, include_receipts=True)
        for r in result.receipts:
            yield r.provider, [j for j in result.jobs if j.company == r.provider], r.status, r.confirmed_empty
    else:
        from jobradar.providers import build_providers
        from jobradar.fetch_worker import fetch_provider
        for p in build_providers(json.loads((ROOT/'config/targets.json').read_text())):
            name = f'{p.source}:{p.provider_slug}'
            try:
                rows = fetch_provider(p, 'employer-proof', timeout=240 if p.source=='amazon' else 145)
            except Exception as exc:
                print(name, 'failed:', type(exc).__name__, str(exc)[:240] if p.source == 'pinpoint' else '', flush=True)
                yield name, [], 'error', False
            else:
                yield name, rows, 'success', not rows and p.source == 'greenhouse'


def proof(feed):
    chosen = os.environ.get('TEAM_ROUTES','').strip()
    only = list(dict.fromkeys(v.strip() for v in chosen.split(',') if v.strip())) if chosen else None
    if chosen and (feed != 'teams' or not only):
        raise ValueError('Invalid team recheck')
    snapshots = observe(feed, only=only)
    report = {k: dict(verify(k,snapshots,[],False), collection='not_observed') for k,v in snapshots.items()}
    out = ROOT / ('employer-' + feed + '.json')
    out.write_text(json.dumps(report, indent=2))
    seen = set()
    for key, rows, state, empty in records(feed,only):
        if key in seen or key not in snapshots:
            raise ValueError('Unexpected route ' + key)
        seen.add(key)
        complete = state == 'success' or (state == 'empty' and empty)
        corporate = key == 'workday:bostondynamics' and any(j.run_id.endswith(':corporate') for j in rows)
        partial = corporate or any(getattr(j,'employer_index',False) for j in rows)
        native = key in ('teamtailor:moove', 'official:49ers', 'FanDuel', 'DraftKings', 'Dabble', "Bally's Corporation")
        receipt = verify(key, snapshots, rows, complete, empty=empty, native=native, listing_only=partial)
        def field(job, name):
            return job.get(name) if isinstance(job,dict) else getattr(job,name,None)
        receipt.update(collection=state, collected=len(rows),
                       description_missing=sum(not (field(j,'description') or '').strip() for j in rows),
                       undated=sum(not field(j,'posted_at') for j in rows),
                       destinations=sorted({host(field(j,'url')) for j in rows})[:6])
        report[key] = receipt
        print(key, len(rows), state, [r['evidence'] for r in receipt['pages']], flush=True)
        out.write_text(json.dumps(report, indent=2))
    if seen != set(snapshots):
        raise RuntimeError('Not all configured routes returned receipts')
    totals = summary(report)
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as step:
        held = sum(not r['closure_authority'] for r in report.values())
        print(f'{feed} — {len(seen)} routes attempted, {held} held. No publication.', file=step)
        print('Exact ID sets:',totals['exact_id_sets'],file=step)
        print('Review changed or missing routes:', totals['route_review'],file=step)


if __name__ == '__main__':
    if os.environ.get('GITHUB_ACTIONS') != 'true' or any(
            v and k.startswith(('SUPABASE_', 'DISCORD_')) for k,v in os.environ.items()):
        raise SystemExit('Requires a credential-free hosted runner')
    proof(sys.argv[1])
