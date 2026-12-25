# Employer verification for Job Radar

Effective for the collector release prepared 2026-12-25 UTC. The hosted GitHub Actions collectors own these checks. Production still uses the Cloudflare schedule, the existing database and one notification sender per feed. The former Hugging Face scraper is retired. Run no collectors, browsers, tests or databases on a workstation.

## Where to look

| Feed | Registration and collector | Receipt |
| --- | --- | --- |
| Robotics, 60 | `config/employer_pages.json` keyed to `config/targets.json`, then `run.py` | `data/runtime/latest_manifest.json` |
| Technology, 16 | Same paths in `misterplusev/job-radar-tech` | `data/runtime/latest_manifest.json` |
| Sports teams, 152 routes for 124 clubs | `sports_teams/official_careers_registry.json`, `sports_teams/sources.json`, `sports_teams/live_refresh.py` | `sports_teams/data/runtime/latest_scrape_manifest.json` and coverage report |
| Sportsbook, 24 | `sportsbook/employer_pages.json`, `sportsbook/scripts/providers/`, `sportsbook/scripts/scrape.py` | `sportsbook/data/runtime/latest_scrape_manifest.json` |

The shared logic is in `jobradar/employer.py`. Keep both copies identical. The club registry can assign several employer pages to one source, several boards to a club or a single shared owner to multiple clubs. The count of 252 is a count of configured routes. Published jobs can overlap.

## How an observation works

1. At the start of a hosted collection, read the registered employer pages before invoking the inventory adapters. Some employers use a branded hosted board as their public careers page. Record the actual URL read. A page matching its own configured destination cannot confirm delegation just by loading.
2. Coalesce identical requests per feed. Serialize reads per host, place a bound on size, wait time and redirects, and defer the remaining verification reads on a refusing host for this run. The verifier never sends database or webhook credentials, follows an arbitrary off-host redirect, or automatically adopts a newly discovered board. For selected same-site listings also inspect the public job links in the site's sitemap. Challenges remain unresolved.
3. Check page links, iframe targets, recognized embedded board settings, exact tenant identities and posting IDs against the configured adapter's output. A complete paginated adapter may use the public feed behind an employer link. A company's primary web page may show only featured roles. Do not infer an empty inventory from missing HTML, a dynamic shell or one page of results.
4. Record provider success and employer evidence separately. Distinguish a matching board link from an independently matched ID set. Hold removals on conflicting, incomplete or absent evidence. Quarantine a changed board instead of switching destinations or writing a conflicting inventory. Preserve earlier observations. The verification layer does not delete historical records, invent dates or enqueue a historical replay.
5. Read the per-provider `employer` object and the aggregate `employer_verification` (teams use `discovery` with `mode=current_employer_pages`). Compare site response, observation time, board IDs, visible and unmatched ID counts, recorded examples, descriptions, missing posted dates and hold status. A green workflow alone does not establish inventory health.

| Evidence | Meaning |
| --- | --- |
| exact_ids | Every collected posting has a distinct ID, and both visible ID sets are equal. This checks the visible list only. |
| delegated | The site explicitly linked the registered board. This does not independently count every job. |
| direct_collection | An existing employer-specific collector read the official inventory using its own pagination or reconciliation checks. |
| partial_ids / disagreement | Only a subset was visible, or the site displayed IDs absent from the adapter. Review site filters, paging and timestamps. |
| unverified | No conclusive matching evidence. Review the HTTP result, the identity of the published destination and the actual employer page. |
| board_changed / malformed_inventory | Quarantine the route and review the conflicting identity or data. |

Only complete and confirmed observations may authorize removal. Empty inventories also need explicit confirmation. Robotics and tech always use the publisher's per-origin branch and require a persisted provider receipt. A Boston corporate listing never authorizes Workday removals. Teams preserve unverified observations, including retired replacements, and apply the existing cross-listing rule. Sportsbook gates each company's removals separately and preserves listing-only results. Positive sightings remain collectible during an inconclusive page check. Prior rows held during failures may still be active in the database. This release does not implement a new database lifecycle, database-wide deletion policy or dashboard badges.

## Diagnosing changes

- Corvus Robotics now uses Greenhouse board `corvusrobotics` linked from [the employer](https://www.corvus-robotics.com/careers). The old Ashby route returned 404. Review the old URLs separately before retiring them.
- [Impulse Space](https://www.impulsespace.com/careers) publishes a total and Pinpoint posting links. Its collector validates the entire corporate list and joins the Pinpoint descriptions by UUID. The old [Ashby board](https://jobs.ashbyhq.com/impulse) identifies Impulse Labs. Preserve the old records for separate review. Do not fabricate a publication date when a listing lacks one.
- The Ashby `swoop` board belongs to Swoop Technologies. The prior Swoop Aero label was incorrect. Confirm any new employer separately.
- A newly linked ATS is a review candidate. Verify the employer name, tenant, job IDs, detail links, pagination and scope on the official site. Update the page registry and adapter together. Keep the old origin on hold unless separately reconciled. Check for duplicate application or delivery history before reconciling old and new URLs.
- An HTTP 403, 429, challenge or timeout cannot establish an empty board. Do not bypass it. Check the employer's current public page, the existing Workday freshness receipt and the next normal scheduled attempt.

## Hosted verification and recovery

Use the GitHub Actions **Employer evidence (read-only)** workflow in each repository for a bounded comparison without publication, database access or Discord. Inspect every `employer-*.json` artifact and the job summary. The workflow completes on a full set of receipts even when individual sources fail. Missing or duplicate routes fail the inventory test. The standalone check uses fresh web reads without production caches and may differ from a scheduled cycle. It does not prove a database write, rendered dashboard parity or message delivery.

For a focused sports-team check, use the optional `team_routes` input on the main repository's read-only workflow. Supply exact registry keys separated by commas. It restricts the check to those teams and rejects unknown keys before any requests. Leave the field empty to inspect the complete repository.

For each release, run **Jobs regression checks** on the exact commits. Check both scheduled slots after deployment, including each module's manifest, database writes, source-specific holds, board health and delivery acknowledgements. A degraded result requires triage even when publication succeeded. Do not dispatch an extra sender. If a regression affects one employer, hold that route and fix forward. To roll back the release, revert the feature commits on a new reviewed branch in both repositories, run the hosted suites, and preserve safety holds. Do not reset shared history or re-enable known incorrect boards. No schema rollback is needed.
