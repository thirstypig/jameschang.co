# Setup plan (2026-11-30)

Plans only. Nothing here has been installed or executed.

## Audit snapshot

- Stack: static HTML/CSS/JS on GitHub Pages; Python 3 sync scripts in `bin/` run by GitHub Actions cron workflows.
- Structure: one folder per page (`/`, `now/`, `projects/`, `admin/`, `bucketlist/`, `privacy/`, `terms/`, `app/`, OAuth callbacks), shared `notebook.css`/`script.js`/`assets/`, scripts in `bin/`, tests in `tests/`, docs in `docs/`.
- Tests: pytest, 13 test files (unit tests for the sync scripts plus `tests/test_site_e2e.py`, an HTTP-level E2E suite), run in CI by `ci-tests.yml` and locally by the pre-commit hook.
- Playwright: not a test dependency. The E2E suite fetches HTML over HTTP and parses it; it does not run JavaScript or click anything.
- Secrets: none found in plaintext. `.env` is in `.gitignore`. Encrypted token files are committed by design. Test fixtures contain fake token-shaped strings to exercise the secret-leak guard.
- Logging: sync scripts print warnings and errors and record per-feed heartbeats; pages have none (expected).

## Testing plan

The gap is behavior that only exists once JavaScript runs: the /now feed
widgets, the admin curtain and editors, the theme toggle. The stdlib E2E suite
cannot see any of it.

Tools to install: `pytest-playwright` (keeps everything in Python and pytest,
matching the repo's no-Node rule) plus `playwright install chromium` in CI.
Reuse the local HTTP server pattern from `tests/test_site_e2e.py`.

First flows to cover, in priority order:

1. Admin curtain: footer login with the test hash opens `/admin/`, a wrong password does not, and the cockpit sections render from the committed `admin/cockpit.json`.
2. /now page renders every feed section from the committed data, and the third-party wishlist section removes itself cleanly when its fetch fails (the expected case on localhost).
3. Admin editors (goals, money, ideas): a validation error keeps what was typed in the form (a real regression recorded in CLAUDE.md), with the GitHub API stubbed so nothing is written.
4. Theme toggle and print: light/dark switch persists across a reload; the print media emulation of the homepage still matches what `resume.pdf` is generated from.
5. Navigation: top nav and the cross-project nav on `/projects/*` reach every page with no console errors (CSP violations show up here).

Trade-off: Chromium in CI adds install time to every push. Running Playwright
in a separate job that only triggers on HTML/JS/CSS changes would contain it.

## Module isolation plan

The current layout already maps to feature folders, so this is mostly about
keeping it that way. Page folders never move.

- Features: `now/` (plus its feeds in `bin/update-*.py`), `projects/<name>/`, `admin/` (cockpit, health, goals, money, ideas, docs hub), `bucketlist/`, OAuth callbacks.
- Shared: `notebook.css`, `script.js`, `assets/`, `bin/_shared.py`, `admin/gh.js` within the admin area.

Order, lowest risk first (only where it pays off):

1. Sync scripts: already one file per feed on top of `bin/_shared.py`; keep new feeds in new files.
2. `/projects/*`: decide whether `projects/projects.css` merges into `notebook.css` (CLAUDE.md defers this).
3. `script.js`: if it grows feature-specific code (for example the curtain), split that into a file loaded only where needed. Riskiest step, since every page loads it and the CSP parity tests pin script sources.

What could break: CSP meta tags that list script sources, relative paths to
shared assets, the print stylesheet behind `resume.pdf`, and the E2E tests that
assert exact page structure.

## Logging plan

- Sync scripts (the only server-like code): keep the existing pattern of stderr warnings plus `record_heartbeat` in `bin/_shared.py`, which the staleness monitor and the `/admin/` health strip already read. New feeds must emit a heartbeat, including `parent:child` slugs with a top-level parent row.
- GitHub Actions logs are public on this repo, so never print token values, response bodies that might carry them, or private repo contents.
- Pages: there is no server, so no server logging and no backend should be added. At most, client-side error reporting; not recommended, since it would mean another third-party origin in the CSP and an update to the privacy policy.
