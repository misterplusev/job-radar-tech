# Tech Job Radar

## Employer verification · 2026-12-25 UTC

The scheduled collector checks each registered employer page and records source-specific closure authority. See the [operator guide](EMPLOYER_VERIFICATION.md) for evidence levels, cloud verification, known gaps and recovery. A successful provider request alone cannot authorize missing-job cleanup.


**December 12, 2026 UTC.** [Status and run evidence](https://github.com/misterplusev/job-radar/blob/master/docs/job-scrapers/STATUS.md) · [Issue log](https://github.com/misterplusev/job-radar/blob/master/docs/job-scrapers/REPAIRS_20261212.md) · [Runbook](https://github.com/misterplusev/job-radar/blob/master/docs/job-scrapers/RUNBOOK.md) · [Cloud audit](https://github.com/misterplusev/job-radar/actions/workflows/jobs-audit.yml)

The [December 11 21:37 UTC run](https://github.com/misterplusev/job-radar-tech/actions/runs/48881004046) collected all 16 sources and 5,572 jobs. The subsequent [release checks](https://github.com/misterplusev/job-radar-tech/actions/runs/48956253600) covered 124 tests. 120 passed and four scheduler-only tests ran in the owning job-radar repository. Duplicate IDs or repeated URLs now prevent cleanup of incomplete boards. The hosted audit reports repeated empty employer boards and the oldest pending alert. Compare the latest scheduled manifest and queue with the dated receipt. The scheduler's global health also covers three other feeds.

The registry contains 14 Greenhouse and two Ashby boards. The shared publisher is pinned in both repositories. Keep its normalized digest identical, run both hosted suites and review any change in board count. A partially successful observation can retire missing jobs only for an independently verified source. Unverified ownership, incomplete listings and missing provider telemetry prevent that cleanup. Preserve existing text during incomplete observations. Budget first-time rewrites at 1,500 per cycle. Check exclusion counts and queued intents separately. A 14-day posting-age rule limits alerts. All collected openings stay searchable while active.

Providers execute in bounded subprocesses and incomplete HTTP/pagination results
raise errors. Cleanup uses request-size-bounded batches and confirmed update counts.
Partial runs preserve unverified listings and produce a degraded manifest.
Notifications use an RLS-protected persistent queue; delivery is acknowledged after
Discord returns a message ID. Existing listings are not mass-replayed. Delivery is
at-least-once if acceptance succeeds but the acknowledgement is lost.

Run receipts are uploaded as `job-radar-receipt`, including
`data/runtime/latest_manifest.json`. Inspect provider completeness and delivery
totals, not just the workflow icon. The scheduler source and pause/rollback runbook
live in `misterplusev/job-radar/runtime/cloudflare` and its shared scraper docs.

## Current production

- Repository default branch: `master`; workflow `.github/workflows/pipeline.yml`.
- Schedule: every 12 hours at 09:37 and 21:37 UTC, started by the Cloudflare scheduler (`runtime/cloudflare/worker.mjs` in `misterplusev/job-radar`).
- Entry point: `python run.py ingest`; then `python run.py render --out out/dashboard.html` uploads a workflow artifact.
- Targets: `config/targets.json`; active targets use Greenhouse and Ashby adapters in `jobradar/providers/`.
- Tables: `tech_jobs`, `tech_job_scrape_runs`, `tech_applications`; view `tech_jobs_with_applied` in the shared Supabase project.
- Board: [Tech jobs](https://misterplusev.github.io/jobradar-tech-board/). Its static frontend is a separate board repository; rendering the workflow artifact does not redeploy it.
- Secrets: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `DISCORD_WEBHOOK_JOBS`; schema step uses `SUPABASE_ACCESS_TOKEN` and `SUPABASE_PROJECT_REF`.

The dashboard uses the separate authenticated `job_application_marks` table. Legacy application tables remain distinct.

Tech collection and notification configuration is separate from the robotics module. New jobs are written to a notification table before they are stored (`tech_job_notifications`), and every run sends whatever is still waiting, so a failed send is retried on the next run. See the shared architecture for actual pacing and recovery limitations.

## Working on the code

Use hosted execution and tests only. Read the workflow, current provider source, module schema and applicable local instructions before running commands. `run.py ingest` can write production and send alerts when secrets are present; it is not a read-only inspection. `db/apply_schema.py` applies SQL. Preserve local uncommitted work.

Optional scoring, LLM judging and resume/cover-letter generation code remains in this repository. Those commands are separate from the scheduled ingestion workflow and are not automatically run in production. A generated document or board checkbox is not an application submission.

This repository is public. Keep credentials, personal skills matrices, resumes and private application records out of new commits and public artifacts. Never put service-role keys in a frontend. Preserve employer evidence and immutable discovery dates.
