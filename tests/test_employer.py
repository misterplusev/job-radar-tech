"""Credential-free tests for employer routing and publication authority."""
import unittest
from unittest.mock import patch, Mock
from jobradar import employer as e
from jobradar.providers import build_providers

PAGE = 'https://example.org/careers'
BOARD = 'https://job-boards.greenhouse.io/example'
ROWS = [{'url': BOARD + '/jobs/123456', 'title':'Developer'}]


def check(*links, rows=ROWS, state='ok', complete=True, **kw):
    return e.verify('example', {'example':[(PAGE, BOARD, state, set(links))]}, rows, complete, **kw)


class Verification(unittest.TestCase):
    def test_msg_talent_signup_does_not_count_as_an_opening(self):
        links=e.parse_page('<a href="/?gh_jid=921331">Join our Network</a><a href="/details?gh_jid=921331">Apply</a><a href="/?gh_jid=912345">Analyst</a>',
                           'https://www.msgrangers.com/jobs/')
        self.assertEqual({e.posting_id(x) for x in links}-{""},{"912345"})

    def test_employer_sitemap_matches_only_same_domain_job_ids(self):
        xml = b"<urlset><url><loc>https://example.org/jobs/one-123456</loc></url><url><loc>https://elsewhere.org/jobs/987654</loc></url></urlset>"
        self.assertEqual(e.sitemap_links(xml, PAGE), {'https://example.org/jobs/one-123456'})
        self.assertEqual(e.sitemap_links(b"<!DOCTYPE html>",PAGE),set())
        self.assertFalse(check(BOARD, rows=[{'url':'https://jobs.ashbyhq.com/other/123456'}])['closure_authority'])

    def test_exact_registry_coverage(self):
        configured = {f'{p.source}:{p.provider_slug}' for p in build_providers(e.load('config/targets.json'))}
        routes = e.routes('providers')
        self.assertEqual(set(routes), configured)
        if (e.ROOT/'sports_teams').exists():
            self.assertIn('greenhouse:corvusrobotics',routes)
            self.assertIn('pinpoint:impulsespace',routes)
            self.assertFalse({'ashby:corvus-robotics','ashby:impulse'} & configured)
            self.assertEqual(len(routes),60)
            teams = e.routes('teams')
            self.assertEqual(len(teams),152)
            self.assertEqual(teams["official:www.msgrangers.com"][0][0],"https://www.msgrangers.com/jobs/")
            self.assertTrue(all('/jobs/success/' not in url.lower() for rr in teams.values() for url,_ in rr))
            self.assertEqual(set(teams), {k for t in e.load('sports_teams/official_careers_registry.json')
                                          for k in t['source_keys']})
            self.assertEqual(len(e.routes('sportsbook')),24)
        else:
            self.assertEqual(len(routes),16)
        self.assertTrue(all(u.startswith('https://') for pairs in routes.values() for u,_ in pairs))

    def test_provider_changed_even_when_old_board_responds(self):
        r = check('https://jobs.ashbyhq.com/newboard')
        self.assertTrue(r['changed'])
        self.assertFalse(r['closure_authority'])
        self.assertFalse(e.verify('unknown', {}, ROWS, True)['closure_authority'])

    def test_verified_delegation_distinct_from_id_parity(self):
        r = check(BOARD)
        self.assertEqual(r['pages'][0]['evidence'],'delegated')
        self.assertTrue(r['closure_authority'])
        r = check(PAGE + '?gh_jid=123456')
        self.assertEqual(r['pages'][0]['evidence'],'exact_ids')
        self.assertTrue(r['closure_authority'])
        self.assertEqual(r['description_missing'],1)
        self.assertEqual(r['undated'],1)

    def test_equal_totals_wrong_ids_partial_and_duplicates(self):
        for result in (check(BOARD, BOARD+'/jobs/999999'),
                       check(BOARD, BOARD+'/jobs/123456', rows=ROWS+[{'url':BOARD+'/jobs/222222'}]),
                       check(BOARD,rows=ROWS*2),check(BOARD,rows=[{'url':'javascript:bad'}])):
            self.assertFalse(result['closure_authority'])

    def test_malformed_or_blocked_does_not_grant_closure(self):
        for state in ['http_404','http_429','host_deferred','challenge_or_soft_error']:
            self.assertFalse(check(BOARD,state=state)['closure_authority'])
        self.assertFalse(check(BOARD,complete=False)['closure_authority'])
        self.assertFalse(check(BOARD,listing_only=True)['closure_authority'])
        self.assertFalse(check(BOARD,rows=[])['closure_authority'])
        self.assertTrue(check(BOARD,rows=[],empty=True)['closure_authority'])
        self.assertFalse(check(BOARD+'/jobs/123456',rows=[],empty=True)['closure_authority'])
        self.assertFalse(check('https://job-boards.greenhouse.io.example.org/example')['closure_authority'])

    def test_shared_page_read_once_and_no_guessing(self):
        reader = Mock(return_value=('ok', {BOARD}))
        with patch.object(e,'routes',return_value={'one':[(PAGE,BOARD)], 'two':[(PAGE,BOARD+'2')]}):
            observed = e.observe('example', reader)
        reader.assert_called_once_with(PAGE)
        self.assertTrue(e.verify('one',observed,ROWS,True)['verified'])
        self.assertFalse(e.verify('two',observed,ROWS,True)['verified'])

    def test_embeds_and_ancillary_links(self):
        links = e.parse_page('<iframe src="https://boards.greenhouse.io/embed/job_board?for=example"></iframe>'
                             '<a href="https://cdn.example.org/ee671819-5527-4582-ae76-9b4353185803">video</a>',PAGE)
        self.assertTrue(check(*links)['closure_authority'])
        self.assertEqual(check(*links)['pages'][0]['visible_ids'],0)

    def test_unknown_recheck_scope_fails_before_request(self):
        reader=Mock()
        with self.assertRaises(ValueError):
            e.observe('providers',reader,only=['https://example.com/'])
        reader.assert_not_called()

    def test_host_cooldown_does_not_retry_or_block_other_hosts(self):
        reader = Mock(return_value=('http_429',set()))
        mapping = {'a':[(PAGE,BOARD)],'b':[(PAGE+'2',BOARD)],'c':[('https://elsewhere.org/jobs',BOARD)]}
        with patch.object(e,'routes',return_value=mapping):
            observed = e.observe('ignored',reader)
        self.assertEqual(reader.call_count,2)
        self.assertEqual(sorted(v[0][2] for v in observed.values()),['host_deferred','http_429','http_429'])
