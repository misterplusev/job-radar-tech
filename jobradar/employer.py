"""Employer-first job verification. No credentials, discovery writes or automatic target switching."""
from __future__ import annotations

import hashlib
import json
import re
import time
from collections import defaultdict
from xml.etree import ElementTree
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
BOARD = {'greenhouse': 'job-boards.greenhouse.io', 'lever': 'jobs.lever.co', 'ashby': 'jobs.ashbyhq.com'}
WORKDAY = {
    'bostondynamics': 'bostondynamics.wd1.myworkdayjobs.com/Boston_Dynamics',
    'rockwellautomation': 'rockwellautomation.wd1.myworkdayjobs.com/External_Rockwell_Automation',
    'autostore': 'autostore.wd3.myworkdayjobs.com/autostore',
}


# Selected employers also publish job detail links on their own domain.
# Only consult a public job sitemap when the corporate site itself is readable.
SITEMAP_HOSTS = frozenset({
    'careers.withwaymo.com', 'zipline.com', 'nuro.ai', 'motional.com', 'wing.com',
    'stripe.com', 'databricks.com', 'mongodb.com', 'careers.airbnb.com',
    'instacart.careers', 'prizepicks.com', 'ursamajor.com', 'epirusinc.com',
    'skydio.com', 'robinhood.com', 'careers.robinhood.com',
})


def sitemap_links(data, url):
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():
        return set()
    root = ElementTree.fromstring(data)
    if root.tag.split('}')[-1] != 'urlset':
        return set()
    links = set()
    for node in root.findall('./{*}url/{*}loc'):
        link = (node.text or '').strip()
        if urlsplit(link).scheme == 'https' and host(link) == host(url) and posting_id(link):
            links.add(link)
    return links


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf8'))


def routes(feed):
    """Each (owner page, published destination) pair must retain its own evidence."""
    out = defaultdict(set)
    if feed == 'teams':
        for team in load('sports_teams/official_careers_registry.json'):
            for key in team['source_keys']:
                links = [r for r in team['routes'] if r.get('source_key') == key]
                if key == 'official:49ers':
                    links = [{'board_url': 'https://www.49ers.com/employment/'}]
                if not links:
                    raise ValueError(f'Missing team route {key}')
                for r in links:
                    page = r.get('official_page') or team['official_entry_url']
                    # A historical route proof can start at one old posting or
                    # another club's site. Never use its IDs as this club's list.
                    if key.startswith("official:www.msg"):
                        page = r['board_url']
                    elif re.search(r'/jobs/(?:success/)?\d{4,}', urlsplit(page).path, re.I):
                        page = team['official_entry_url']
                    out[key].add((page, r['board_url']))
    elif feed == 'sportsbook':
        for name, (page, board) in load('sportsbook/employer_pages.json').items():
            out[name].add((page, board))
    else:
        for key, page in load('config/employer_pages.json').items():
            kind, slug = key.split(':', 1)
            board = page
            if kind in BOARD:
                board = f'https://{BOARD[kind]}/{slug}'
            if kind == 'pinpoint':
                board = 'https://impulsespace.pinpointhq.com/postings'
            if kind == 'workday':
                board = 'https://' + WORKDAY[slug]
            out[key].add((page, board))
    return {key: sorted(value) for key, value in out.items()}


def host(url):
    return (urlsplit(url).hostname or '').lower().removeprefix('www.')


def clean(url):
    p = urlsplit(url)
    return (p.hostname or '') + p.path[:150]


def board_id(url):
    """Recognize official job-board links and Greenhouse embeds, never similar domains."""
    u = urlsplit(url)
    path = u.path.strip('/').split('/')
    h = host(url)
    if h in ('boards.greenhouse.io', 'job-boards.greenhouse.io', 'boards-api.greenhouse.io'):
        slug = path[0]
        if slug == 'embed':
            slug = (parse_qs(u.query).get('for') or [None])[0]
        if path[:2] == ['v1', 'boards'] and len(path) > 2:
            slug = path[2]
        if slug and re.fullmatch(r'[\w.-]+', slug):
            return 'greenhouse:' + slug.lower()
    if h in ('jobs.ashbyhq.com', 'jobs.lever.co') and re.fullmatch(r'[\w.-]+', path[0]):
        return ('lever:' if 'lever' in h else 'ashby:') + path[0].lower()
    return ''


def normalized(url):
    p = urlsplit(url)
    path = unquote(p.path).rstrip('/').casefold()
    if host(url).endswith('.myworkdayjobs.com'):
        path = re.sub(r'^/[a-z]{2}-[a-z]{2}/', '/', path)
    return host(url), path


def matches(link, board):
    if board_id(board):
        # A link to one job does not delegate a complete inventory.
        return board_id(link) == board_id(board) and not posting_id(link)
    if normalized(link) != normalized(board):
        return False
    # Some platforms distinguish boards by a query value on the same host/path.
    query = {k.lower(): v for k, v in parse_qs(urlsplit(link).query).items()}
    return all(query.get(k.lower()) == v for k, v in parse_qs(urlsplit(board).query).items()
               if k.lower() not in {'lang','locale','o','w','wc','we'})


def posting_id(url):
    p = urlsplit(url)
    q = {k.lower(): v for k, v in parse_qs(p.query).items()}
    for key in ('gh_jid', 'gh_job_id', 'opportunityid', 'jobid', 'job_id'):
        if key in q and re.fullmatch(r'[\w-]{4,}', q[key][0]):
            return q[key][0].lower()
    m = re.search(r'/(?:jobs?|positions?|open-roles|careers|openings|job-openings)/(?:[^/]+/)*(?:[\w-]+-)?(\d{5,})/?$', p.path, re.I)
    if m:
        return m[1]
    m = re.search(r'/([0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})(?:/apply|/application)?/?$', p.path, re.I)
    if m and (host(url) in ('jobs.ashbyhq.com','jobs.lever.co') or
              (host(url).endswith('.pinpointhq.com') and '/postings/' in p.path) or
              (host(url).endswith('skydio.com') and '/careers/' in p.path)):
        return m[1].lower()
    return ''


def parse_page(html, url):
    soup = BeautifulSoup(html, 'html.parser')
    links = {url}
    talent_ids = set()
    for node in soup.select('a[href], iframe[src], script[src], [data-href]'):
        if host(url) in ('msgknicks.com','msgrangers.com') and node.name == 'a':
            # Each signup has a heading link and a separate application CTA.
            # Ignore both links for that ID, just as the MSG adapter does.
            if node.get_text(' ', strip=True).lower() in ('join our network','join our talent community'):
                ident = posting_id(urljoin(url, node.get('href') or ''))
                if ident:
                    talent_ids.add(ident)
                continue
        raw = node.get('href') or node.get('src') or node.get('data-href')
        if not raw:
            continue
        try:
            link = urljoin(url, raw.strip())
            if urlsplit(link).scheme in ('https','http') and host(link):
                links.add(link)
        except ValueError:
            continue
    # Include explicit ATS URLs in embedded page state. Never navigate to them automatically.
    links.update(re.findall(r'https://(?:jobs\.(?:ashbyhq\.com|lever\.co)|(?:job-)?boards\.greenhouse\.io)/[\w./?=%&-]+',
                            html.replace(r'\/', '/')))
    for match in re.finditer(r'(?:boards-api\.greenhouse\.io/v1/boards/|boards\.greenhouse\.io/embed/job_board[^"<> ]{0,80}?[?&]for=)([\w.-]+)', html, re.I):
        links.add('https://job-boards.greenhouse.io/' + match[1])
    if talent_ids:
        return {u for u in links if posting_id(u) not in talent_ids}
    return links


def request_page(url):
    """Only fetch operator-registered HTTPS pages. Record external redirects without following."""
    current = url
    start = time.monotonic()
    with requests.Session() as session:
        session.trust_env = False
        for _ in range(4):
            p = urlsplit(current)
            if p.scheme != 'https' or p.username or p.password or p.port not in (None, 443) or host(current) != host(url):
                return 'unapproved_redirect', set()
            with session.get(current, timeout=(4, 9), allow_redirects=False, stream=True,
                             headers={'User-Agent': 'JobRadar/1.0 (public careers verification)'}) as r:
                if r.is_redirect:
                    target = urljoin(current, r.headers['Location'])
                    if host(target) != host(url):
                        return ('external_redirect', {target}) if urlsplit(target).scheme == 'https' else ('bad_redirect', set())
                    current = target
                    continue
                if r.status_code != 200:
                    return f'http_{r.status_code}', set()
                data = bytearray()
                for chunk in r.iter_content(65536):
                    data.extend(chunk)
                    if len(data) > 6_000_000 or time.monotonic() - start > 22:
                        return 'over_budget', set()
                if urlsplit(url).path == '/sitemap.xml':
                    return 'ok', sitemap_links(bytes(data), url)
                body = data.decode('utf8', errors='replace')
                if re.search(r'<title[^>]*>\s*(Just a moment|Access denied|Attention required|Page not found|Robot Check)|id="challenge-form"', body, re.I):
                    return 'challenge_or_soft_error', set()
                return 'ok', parse_page(body, current)
    return 'redirect_limit', set()


def observe(feed, reader=request_page, *, only=None):
    mapping = routes(feed)
    if only is not None:
        if not only or not set(only) <= mapping.keys():
            raise ValueError('Unknown employer evidence target')
        mapping = {k: mapping[k] for k in only}
    locks = defaultdict(Lock)
    blocked = set()

    def get(page):
        domain = host(page)
        with locks[domain]:
            if domain in blocked:
                return 'host_deferred', set()
            try:
                state, links = reader(page)
                if state in ('http_429','http_403','challenge_or_soft_error'):
                    blocked.add(domain)
                return state, links
            except Exception as exc:
                return type(exc).__name__, set()
            finally:
                if reader is request_page:
                    time.sleep(.35)

    def read_registered(page):
        state, links = get(page)
        stamp = datetime.now(timezone.utc).isoformat()
        extra = 'unused'
        if state == 'ok' and host(page) in SITEMAP_HOSTS and not any(board_id(u) for u in links):
            extra, xml = get(urljoin(page, '/sitemap.xml'))
            if extra == 'ok':
                links = links | xml
                extra = f'{len(xml)} job IDs'
        return state, links, stamp, extra

    urls = sorted({page for rows in mapping.values() for page, _ in rows}, key=lambda u: (hashlib.sha256(u.encode()).digest(), u))
    with ThreadPoolExecutor(max_workers=6) as pool:
        pages = dict(zip(urls, pool.map(read_registered, urls)))
    return {key: [(page, board, *pages[page]) for page, board in rows] for key, rows in mapping.items()}


def _check(page, board, state, links, observed_at=None, sitemap="unused"):
    candidates = sorted({board_id(u) for u in links if board_id(u)})
    delegated = page != board and any(matches(u, board) for u in links)
    ids = {posting_id(u) for u in links if
           (host(u) == host(page) or host(u) == host(board) or
            (board_id(board) and board_id(u) == board_id(board))) and
           (not board_id(u) or board_id(u) == board_id(board))} - {''}
    receipt = dict(page=page, status=state, linked=delegated, boards=candidates[:12], visible_ids=len(ids),
                   observed_at=observed_at, sitemap=sitemap)
    if state == 'external_redirect':
        receipt['redirect'] = clean(next(iter(links)))
    receipt['expected_destination'] = clean(board)
    return receipt, ids


def reconcile(observation, jobs=None, complete=False, *, explicit_empty=False, native=False):
    """Keep provider completion, employer delegation and visible inventory parity separate."""
    urls = [j.get('url') if isinstance(j, dict) else j.url for j in jobs or ()]
    seen = {posting_id(u) for u in urls if u}
    valid = all(u and urlsplit(u).scheme in ('http','https') and host(u) and not urlsplit(u).username for u in urls)
    valid = valid and len(set(urls)) == len(urls)
    checked = []
    for page, board, state, links, *details in observation:
        row, ids = _check(page, board, state, links, *details)
        if jobs is not None:
            row['unmatched_ids'] = len(ids - seen)
            row['missing_id_sample'] = sorted(ids - seen)[:5]
            row['same_site_destinations'] = sum(host(u)==host(page) for u in urls if u)
            row['unparsed_urls'] = sum(not u or not posting_id(u) for u in urls)
            row['provider_only_ids'] = len(seen - ids - {''})
        if state not in ('ok','external_redirect'):
            evidence = 'unverified'
        elif jobs is not None and not valid:
            evidence = 'malformed_inventory'
        elif board_id(board) and any(board_id(u) and board_id(u) != board_id(board) for u in urls):
            evidence = 'board_changed'
        elif board_id(board) and row['boards'] and board_id(board) not in row['boards']:
            evidence = 'board_changed'
        elif ids and jobs is not None and ids == seen and len(ids) == len(urls):
            evidence = 'exact_ids'
        elif ids and jobs is not None and ids - seen:
            evidence = 'disagreement'
        elif ids and jobs is not None:
            evidence = 'partial_ids'
        elif row['linked']:
            evidence = 'delegated'
        elif native and state == 'ok' and complete and urls and not (row['boards'] and board_id(board) not in row['boards']):
            evidence = 'direct_collection'
        else:
            evidence = 'unverified'
        row['evidence'] = evidence
        checked.append(row)
    confirmed = bool(checked) and all(r['evidence'] in ('delegated', 'exact_ids','direct_collection') for r in checked)
    # Do not ingest a configured board after the employer explicitly points elsewhere.
    changed = any(r['evidence'] in ('board_changed','malformed_inventory') for r in checked) or not checked
    return dict(checked_at=datetime.now(timezone.utc).isoformat(), pages=checked, verified=confirmed, changed=changed,
                closure_authority=bool(complete and confirmed and not changed and valid and (urls or explicit_empty)))


def summary(checks):
    result = {
        'checked': len(checks),
        'employer_confirmed': sum(c['verified'] and c['provider_complete'] for c in checks.values()),
        'exact_id_sets': sum(bool(c['pages']) and all(p['evidence']=='exact_ids' for p in c['pages'])
                             for c in checks.values()),
        'held': sorted(k for k,c in checks.items() if not c['closure_authority']),
        'route_review': sorted(k for k,c in checks.items() if c['changed']),
    }
    import os
    target = os.getenv('JOBRADAR_EVIDENCE_FILE')
    if target:
        Path(target).write_text(json.dumps(checks),encoding='utf-8')
    result['collection_failures'] = sorted(k for k,c in checks.items() if not c.get('provider_complete',False))
    result['inventory_holds'] = sorted(k for k,c in checks.items() if c.get('provider_complete') and not c['closure_authority'])
    result['collection_status'] = 'degraded' if result['collection_failures'] else 'healthy'
    result['closure_status'] = 'held' if result['held'] else 'verified'
    print('[EMPLOYER]', json.dumps(result), flush=True)
    return result


def verify(key, observations, rows, complete, *, empty=False, native=False, listing_only=False):
    try:
        check = reconcile(observations.get(key, []), rows, complete, explicit_empty=empty, native=native)
        if listing_only:
            check.update(closure_authority=False, listing_only=True)
    except (ValueError, TypeError, AttributeError, KeyError, IndexError) as exc:
        check = dict(pages=[], verified=False, changed=False, closure_authority=False, error=type(exc).__name__)
    if not complete:
        check['closure_authority'] = False
    if check.get('changed'):
        check['verified'] = False
    check['provider_complete'] = bool(complete)
    check['collected'] = len(rows)
    check['description_missing'] = sum(not str((j.get('description') if isinstance(j,dict)
                                         else getattr(j,'description',None)) or '').strip() for j in rows)
    check['undated'] = sum(not (j.get('posted_at') if isinstance(j,dict)
                                 else getattr(j,'posted_at',None)) for j in rows)
    return check
