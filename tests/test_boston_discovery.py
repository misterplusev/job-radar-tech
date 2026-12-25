import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from jobradar import publish

class BostonDiscovery(unittest.TestCase):
    def test_first_discovery_explicit_basis_no_fabricated_posted_at(self):
        now=datetime.now(timezone.utc)
        row=dict(company='Boston Dynamics',ats='workday',title='Robot Field Operations Lead',
                 url='https://bostondynamics.wd1.myworkdayjobs.com/Boston_Dynamics/job/Boston/Role_R12345',
                 posted_at=None,scraped_at=now.isoformat(),is_active=True,
                 source_payload=dict(provider_slug='bostondynamics',run_id='run:corporate'))
        with patch.object(publish,'MODULE_NAME','robotics'),patch.object(publish,'DRY_RUN',True),patch.object(publish,'RELEVANCE_ON',False):
            metrics=dict(no_date=0,old_or_invalid_date=0,outside_domain=0)
            self.assertEqual(publish.queue_new_jobs('', '', [row,dict(row,company='Other')],counts=metrics),1)
            self.assertEqual(metrics,dict(no_date=1,old_or_invalid_date=0,outside_domain=0))
            self.assertIsNone(row['posted_at'])
            marked=dict(row,date_basis='discovery')
            self.assertTrue(publish.recent_notification(marked))
            self.assertTrue(any('First discovered' in f['name'] for f in publish._embed(marked)['fields']))
            for invalid in (dict(is_active=False),dict(source_payload={}),dict(posted_at='invalid'),
                            dict(scraped_at=(now-timedelta(days=365)).isoformat()),dict(scraped_at=(now+timedelta(days=1)).isoformat())):
                self.assertFalse(publish.recent_notification(dict(marked,**invalid)))
