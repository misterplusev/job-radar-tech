import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SQL = (ROOT / "db" / "job_retention.sql").read_text(encoding="utf-8")


class RetentionSafetyTests(unittest.TestCase):
    def setUp(self):
        self.body = SQL.split("as $fn$", 1)[1].split("$fn$;", 1)[0]

    def test_age_based_closure_removed(self):
        self.assertNotIn("is_active = false", self.body)
        self.assertNotIn("interval '14 days'", self.body)
        self.assertIn("'age_closure_disabled', true", self.body)
        self.assertIn("'robotics_jobs_closed_unseen', 0", self.body)
        self.assertIn("'tech_jobs_closed_unseen', 0", self.body)

    def test_modern_marks_protect_all_feeds(self):
        for feed in ("robotics", "tech", "teams", "sportsbook"):
            self.assertIn(
                "not exists (select 1 from public.job_application_marks m "
                f"where m.feed = '{feed}' and m.job_url = j.url)",
                SQL,
            )
        self.assertIn("job_application_marks_feed_url_idx", SQL)

    def test_retention_hold_protects_rows_and_blocks_delete(self):
        for table in ("robotics_jobs", "tech_jobs", "team_jobs", "jobs"):
            self.assertIn(
                f"alter table public.{table} add column if not exists retention_hold boolean not null default false;",
                SQL,
            )
        self.assertIn("old.retention_hold", SQL)
        self.assertIn("trg_prevent_retention_hold_delete_robotics", SQL)
        self.assertIn("trg_prevent_retention_hold_delete_tech", SQL)
        self.assertIn("trg_prevent_retention_hold_delete_team", SQL)
        self.assertIn("trg_prevent_retention_hold_delete_jobs", SQL)
        self.assertIn("not j.retention_hold", SQL)

    def test_age_closed_backfill_from_system_log(self):
        self.assertIn("set retention_hold = true", SQL)
        self.assertIn("robotics_jobs_closed_unseen", SQL)
        self.assertIn("j.closed_at = l.logged_at", SQL)

    def test_legacy_application_protection_retained(self):
        for legacy in ("robotics_applications", "tech_applications", "team_applications", "applications"):
            self.assertIn(f"from public.{legacy} a", SQL)


if __name__ == "__main__":
    unittest.main()
