import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'tools'))
from verify_evidence import feed_for_path

class Workflows(unittest.TestCase):
    def test_only_stable_paths_identify_collectors(self):
        for f,v in [('pipeline','robotics'),('sports-teams','teams'),('sportsbook-scrape','sportsbook')]:
            self.assertEqual(feed_for_path('.github/workflows/'+f+'.yml'),v)
        self.assertEqual(feed_for_path('.github/workflows/pipeline.yml',True),'tech')
        for f in ['job-radar 2026-12-25T00:09:00.000Z recovery','.github/workflows/sportsbook-deliver.yml']:
            with self.assertRaises(ValueError):feed_for_path(f)
        with self.assertRaises(ValueError):feed_for_path('.github/workflows/sports-teams.yml',True)
