# STATUS — jameschang.co
Last updated: 2026-11-30
TL;DR: The résumé site and its automatic /now feeds are running normally, but the /now project cards have been frozen since October 19 until a GitHub access token is regenerated. The open pull request that adds the working rules is waiting on Jimmy's review.

## What it is
- Personal résumé site for James Chang (founder of Aleph Co., senior product manager): the canonical professional profile, whose print stylesheet doubles as the résumé PDF.
- /now: a Derek Sivers-style page with cron-synced data feeds and per-project status cards (13 projects in `bin/projects-config.json`).
- /admin/: "a curtain, not a lock": a public-safe portfolio cockpit plus a docs hub.

## Stack & hosting
- Plain static HTML/CSS/vanilla JS; no build step, no `package.json`.
- Python 3 sync scripts in `bin/`, run by GitHub Actions cron workflows that commit feed updates straight to `main`.
- pytest suite (610 tests) runs in CI (`ci-tests.yml`) on every push to `main`, and in the local pre-commit hook.
- GitHub Pages, custom apex domain. Google Analytics 4 and Search Console.

## URLs
- https://jameschang.co
- https://jameschang.co/now/
- https://jameschang.co/projects/
- https://jameschang.co/admin/ (gated curtain)

## Shipped recently
Most commits are automated feed chores; the human work:
- 2026-11-17: Books on /now come from a hand-kept `books.json`, after Goodreads stopped serving public shelf RSS (~2026-10-27) and the shelf went empty. 8 cron feeds became 6.
- 2026-11-16: CI fix: an MLB test that assumed it was always baseball season failed after the Nov 15 off-season cutoff; its clock is now pinned.
- 2026-11-11: Added STATUS.md for the claude.ai assistant.
- 2026-11-05: Test blocks Claude-encoded home folder paths from the published cockpit snapshot.
- 2026-10-13: SoCal Mini Club membership on the homepage and /now.
- 2026-09-30: /admin/ merged with the cockpit and redesigned: red/amber/green per project, goal tiers, 7-day trends, in-page editors for goals, a money ledger (revenue and costs per project per month) and ideas.
- 2026-09-30: New pages /app/ (describes the jameschang.co Google app) and /terms/; privacy and terms linked from the homepage.
- 2026-09-28: New /now quote.
- 2026-09-24: Pasadena Works and résumé details added to the homepage; two print bugs fixed.
- 2026-09-21: Slower Spotify and Calendar syncs to save GitHub Actions budget. (2026-09-12: local preview moved to port 3090.)

## In progress
- PR #48, "docs: adopt the Vibe Coding Playbook" (https://github.com/thirstypig/jameschang.co/pull/48): adds the playbook rules to CLAUDE.md, `docs/decisions.md`, a spec template and `docs/setup-plan.md` (plans only, nothing installed). Where the playbook conflicts with existing rules, the existing rule wins. This STATUS.md handoff rides on the same PR. Awaiting Jimmy's review.
- Otherwise none: all 152 files in `todos/` are complete or discarded.

## Open issues / blockers
- /now project cards frozen since 2026-10-19: the `TLDR_FETCH_TOKEN` access token is invalid (refused on every repo); the sync safely leaves the page unchanged.
- MLB/FBST go blank on a failed fetch: `update-public-feeds.py` writes its "unavailable" placeholder over the last good content (the trap that blanked Goodreads). Plex keeps last content; these two should too.
- Spotify feed disabled since 2026-10-24 (Spotify developer-mode lockdown). Trakt sync dormant since 2026-04-28 (dropped from /now on purpose).
- Feed staleness monitor paused since 2026-11-05 by choice, so feed outages are silent until it is re-enabled.
- Known limit: project cards judge a push by its latest commit only. Accepted risk: private-repo commit subjects can appear on public /now cards.

## Next up
- Unknown: no roadmap in the repo (`PLAN.md` is the April 2026 redesign plan, not a current one). Candidates from the open issues: fix the MLB/FBST overwrite, restore the project cards.

## Recent decisions
- 2026-11-30: Playbook's `/features` folder rule adapted: each page folder is already the feature folder. Why: a literal `/features` tree would change public URLs.
- 2026-11-17: Goodreads feeds retired for a hand-kept `books.json`. Why: Goodreads dropped public RSS.
- 2026-11-05: Staleness-alert workflow disabled and open `feed-stale` issues closed. Why: unknown (recorded as by choice).
- 2026-10-24: Spotify sync disabled (workflow renamed `.yml.disabled`). Why: failing under Spotify's developer-mode lockdown.
- 2026-09-30: /admin/ public-safe rule amended: cockpit snapshot (hours, spend, folder names, goals) published as-is; session titles and local paths still stripped. Why: unknown.
- 2026-09-30: Goals moved to `admin/goals.json` as the single source of truth; /admin/ no longer read-only. Why: unknown.
- 2026-09-30: Real revenue and cost figures shown on /admin/, with client codenames instead of real names. Why: unknown.
- 2026-09-12: `PORTS.md` retired; `MASTER-PORTS.md` no longer published. Why: unknown.

## Needs Jimmy
- Review and merge PR #48. Pre-merge caveat: the new Status handoff rule says to commit and push STATUS.md each session, but this repo's rule is never commit without your go, and `main` deploys immediately. Confirm which wins for STATUS.md updates.
- Regenerate the `TLDR_FETCH_TOKEN` access token so /now project cards update again.
- Decide whether to re-enable the feed staleness monitor.
