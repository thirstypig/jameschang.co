# CLAUDE.md

<!-- now-tldr -->
The personal site at jameschang.co — homepage, project deep-dives, and a Derek Sivers-style /now page that auto-updates from six cron-synced feeds (WHOOP, Spotify, Plex, MLB stats, fantasy standings, Google Calendar; books moved to a hand-kept `books.json` on 2026-11-17) plus 13 per-project activity cards synced daily from editorial config plus live GitHub events (the old fetch of each source repo's CLAUDE.md was removed 2026-06-04). **Recently shipped** (2026-08-05): a `pin` override so a maintenance-mode project can be held in back-burner regardless of commit recency (first user: one grouped card for five family sites), a `repo_key_mismatch()` detector for the GitHub rename redirect that silently orphaned a project's events, a CI fix — the workflow had been running 157 of 525 tests for four months — and a security fix for the copy layer leaking suppressed text through its heartbeat note. Earlier: a public bucket list, a feed staleness monitor that opens a GitHub issue when anything goes quiet, Google Calendar integration, and the cron-driven /now project hub. Plain HTML/CSS/JS on GitHub Pages — no build step, ~78 KB page weight, Lighthouse 100/100/100/100.
<!-- /now-tldr -->

Operational notes for Claude Code (and any other agent) working on this repo. For human-facing workflow see `README.md`; for design/positioning history see `PLAN.md`; for past solved problems see `docs/solutions/`.

## Stack

- **Plain static HTML/CSS/JS.** No build step. No framework. No `package.json`.
- **Hosting:** GitHub Pages on custom apex domain `jameschang.co` via A/AAAA records + `CNAME`.
- **Python 3 is the only tooling dependency** (local server + WHOOP sync script + résumé PDF generation).

## Repo layout

```
/                       Homepage (index.html + notebook.css + script.js) — Claude Design notebook direction
/now/                   Derek Sivers-style /now page (reads notebook.css)
/projects/              Deep-dive project pages (Aleph, Fantastic Leagues, Judge Tool) — each has sub-pages + dashboard prompt showcase. Loads notebook.css + projects/projects.css.
/privacy/               Privacy policy (required by WHOOP app registration + the Google OAuth app — keep its Limited Use sentence). Loads notebook.css.
/app/ + /terms/         The "jameschang.co" Google OAuth app's homepage (purpose + no-NCII statement) and terms — Google brand review requires them; see docs/solutions/integration-issues/google-oauth-brand-review-needs-an-app-purpose-page.md.
/admin/                 Gated operator area (footer login curtain — a curtain, not a lock). The cockpit (cockpit.js + goals.js + health.js; data cockpit.json / goals.json / portfolio.json) + browsable docs hub (admin/docs/: portfolio PRDs/ADRs + jameschang.co's own guides/solutions/test-plan, indexed by bin/build-docs-index.py). Public-safe content ONLY; noindex + robots-Disallowed. See "Admin area + portfolio docs hub".
/whoop/callback/        OAuth2 redirect target (static page that reads ?code= from URL). Inline-styled utility page, no shared CSS.
/spotify/callback/      OAuth2 redirect target for the Spotify auth flow. Same shape as /whoop/callback/.
/assets/                Images (AVIF/WebP responsive pairs), favicons, OG image, apple-touch-icon
/assets/fonts/          Self-hosted WOFF2 (Geist Mono + Space Grotesk, latin subset) — loaded by notebook.css site-wide
/bin/                   Sync + auth scripts: _shared.py, update-{whoop,spotify,plex,trakt,public-feeds,projects,project-docs}.py, check-feed-health.py, {whoop,spotify,trakt}-{auth,encrypt}.sh, projects-config.json
/.github/workflows/     GitHub Actions (WHOOP, Spotify, Plex, public feeds, projects, project-docs, staleness check; trakt-sync.yml.disabled is dormant)
/docs/solutions/        Internal knowledge base — past solved problems (see /ce:compound)
/todos/                 Code-review findings (see /ce:review)
/resume.pdf             Generated from the homepage print stylesheet (notebook.css @media print)
.whoop-token.enc        AES-encrypted WHOOP refresh token (committed, decrypted at runtime)
.trakt-token.enc        AES-encrypted Trakt refresh token (preserved while the Trakt sync is disabled)
.feeds-heartbeat.json   Timestamped heartbeats per feed (committed by sync workflows)
```

**One design system, two stylesheets.** The Claude Design "notebook" direction was cut over site-wide on 2026-04-27. Every content page (`/`, `/now/`, `/projects/*`, `/privacy/`) loads `/notebook.css` and shares the same design language: forest-green/clay accent, hard-shadow cards, graph-paper grid, Geist Mono + Space Grotesk fonts.

The `/projects/*` deep-dives additionally load `/projects/projects.css` for component-specific classes (`.release`, `.module`, `.snapshot-banner`, `.terminal`, `.lightbox`, `.arch-block`, `.scorecard`, `.feature-list`, `.comp-table`, etc.) — but `work.css` was **retokenized** to consume notebook design tokens (`var(--ink)`, `var(--surface)`, `var(--display)`, etc.) so visually the work sub-pages render in the same notebook aesthetic. Eventually `work.css` could be merged into `notebook.css`; it stays separate for now to avoid bloating the site-wide stylesheet with classes used only on 14 deep-dive pages.

## CSS token system

`notebook.css` is the single source of truth for design tokens. `work.css` references the same tokens — there's only one design language now.

| Token | Purpose |
|-------|---------|
| `--bg`, `--surface`, `--surface-2` | Page background + card surfaces |
| `--ink`, `--dim` | Primary and secondary text |
| `--accent`, `--accent-ink` | Forest green (light) / warm coral (dark), and the readable text on accent surfaces |
| `--rule`, `--tag` | Dividers + tag chips |
| `--grid` | Graph-paper grid color (very low alpha) |
| `--pos`, `--warn`, `--danger` | Status colors (used by `.nb-stat .v` and elsewhere) |
| `--mono`, `--display` | Geist Mono + Space Grotesk WOFF2 (with system fallbacks) |
| `--measure`, `--grid-size`, `--shadow-offset`, `--border-w` | Layout tokens (1100px / 24px / 3px / 1.5px) |

Dark mode is triggered via `@media (prefers-color-scheme: dark)` + an explicit `[data-theme="dark"]` override driven by `script.js` theme toggle (persisted in `localStorage`).

**Cron-script markup.** All /now feed-sync scripts (`update-whoop.py`, `update-spotify.py`, `update-plex.py`, `update-public-feeds.py`, `update-projects.py`) emit notebook-design markup directly — bare `<ul>` / `<li>` / `<span class="when">` styled by the parent `.nb-feed` cascade, plus helper class `.nb-feed-podcast` (Spotify lead-in). WHOOP emits `.nb-grid-4` + `.nb-stat` tiles. The only generic cron-only classes used by every feed are `.feed-empty` and `.feed-updated`. `update-projects.py` additionally emits `.nb-card-footer` (footer strip with surface-2 background, bleeds to card edges) and `.nb-card-shipped` (monospace shipping line inside the footer). Legacy per-feed classes (`.spotify-list`, `.trakt-when`, `.nb-feed-divider`, `.whoop-green`, etc.) were removed when Trakt disabled (2026-04-28) and final cleanup (2026-06-22).

**`<time data-rel>` ↔ `content_changed()` invariant.** Sync scripts skip the `git commit && push` step when the rendered HTML matches the existing HTML modulo time-volatile substrings. `_shared.strip_volatile()` strips both the `Auto-updated …` eyebrow AND the visible text inside `<time data-rel>…</time>` elements (the latter reformats every minute via `now/now.js`). **If you add a new server-rendered relative-time string**, extend `_VOLATILE_REL_TIME_RE` (or add a new pattern) — otherwise every cron run will see a fake "diff" and produce timestamp-only commits across all sync scripts. Full write-up: `docs/solutions/integration-issues/relative-time-html-defeats-content-changed-cache.md`.

## Print stylesheet

`notebook.css` has a `@media print` block (~190 lines) that reorders + restyles the homepage into a résumé PDF. **When adding a new section**, also add an `order` value in the print flex layout, or add `display: none` if the section shouldn't print. Case studies and testimonials are hidden in print (60 lines of prose confuses ATS parsers).

Current print order values (in `notebook.css`):
```
.nb-hero: 0, #about: 1, #experience: 2, #education: 3, #skills: 4, #work: 5, #memberships: 6, #contact: 7, .nb-footer: 8
#testimonials: hidden, #case-studies: hidden
```

The print stylesheet forces ATS-friendly system fonts for all elements that use `var(--mono)` on screen (dates, skill labels, role tags) — Geist Mono / Space Grotesk WOFF2 don't reliably embed in print PDFs. Notebook ornamentation (graph paper, hard shadows, /01–/08 section numbers, terminal block) is fully suppressed.

**Two print traps (found 2026-09-24).** (1) **Memberships print by DOM position**: `.nb-membership:nth-child(n+5) { display: none }` prints the first 4 cards (current roles) and hides the rest (former memberships). Adding a membership at the top silently pushes the last current one out of `resume.pdf` — bump the `n+N` when the count of current roles changes, and keep former memberships last. **Exception (2026-10-13):** SoCal Mini Club is a current membership sitting 5th and is deliberately NOT printed — a 5th printed line spilled `resume.pdf` onto a 4th page holding that one entry. New résumé-worthy roles go above it. (2) **Project cards print as inline flow** (`.nb-card.compact` and its `.nb-card-head` are `display: block` / `inline`), not flex — under flex a description that wraps to a second line overprinted the project name. **Always regenerate the PDF and LOOK at it** (`pdftoppm -png`) after homepage edits; both traps passed every test. The print-only contact line (`.print-contact`, 9pt) carries the phone number deliberately — it is hidden on screen but public in the HTML source and PDF.

Regenerate the PDF with:
```bash
python3 -m http.server 3090 &
SERVER_PID=$!
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --headless --disable-gpu --no-pdf-header-footer \
  --print-to-pdf=resume.pdf http://127.0.0.1:3090/
kill "$SERVER_PID"
```

## /projects/ deep-dive pages (labeled "Projects" in nav)

Each project-with-a-deep-dive has its own folder under `/projects/[slug]/` with sub-pages (how-it-works, tech, roadmap, changelog, dashboard). They share `/projects/projects.css`. Navigation within a project uses `.project-nav`; back to home uses `.crumbs`. The URL path is `/projects/` but all user-facing text reads "Projects" (nav links, breadcrumbs, headings).

**Dashboard prompt pages** (`/projects/[slug]/dashboard/`) showcase the AI-assisted engineering process — the prompt(s) that built the admin dashboard, displayed in terminal-style UI (`.terminal` component in `work.css`). Screenshots use a clickable lightbox (`<dialog>` element). When adding a new dashboard page, ensure the Dashboard tab is added to `.project-nav` in **all** sibling pages.

### Adding a new project deep-dive

See `docs/guides/adding-deep-dive.md` for the full checklist (8 steps covering structure, nav, markers, and tests). The process covers sub-pages, CSP + JSON-LD templates, cross-project nav updates, and test assertions.

**Headshot rotation** — the About section cycles through 7 photos using JS-driven crossfade (5s interval, `script.js`). Images need `object-position` tuning per photo. Respects `prefers-reduced-motion` (freezes on first image). New photos need AVIF + WebP variants and a `.headshot-*` class for positioning.

## Project doc sync (changelog + roadmap)

`bin/update-project-docs.py` runs daily at 6:15 AM PT (13:15 UTC) via `.github/workflows/project-docs-sync.yml`. Each (slug, doctype) sync is driven by a **per-project adapter** — a small callable `(token) → (parsed, error)` that knows how to fetch + parse one project's source-of-truth format. The rendered HTML is then spliced between `<!-- {CHANGELOG|ROADMAP}-START -->` / `<!-- ...END -->` markers on the destination page.

The adapter pattern lets us sync from heterogeneous sources (plain markdown, custom-shape markdown, TypeScript data structures) without forcing every source repo to author a single shared convention. Adapters today:

| Adapter | Source | Doctype | Notes |
|---|---|---|---|
| `parse_changelog` | `docs/changelog.md` | changelog | heading-line convention (see spec below); used by all 3 changelog entries |
| `parse_aleph_roadmap` | `docs/product/roadmap.md` | roadmap | `### Module` H3s, `**Workflow:**` + `**Features:**` bold markers, percent from `## Project Health` table |
| `parse_jt_roadmap` | `docs/PRODUCTION_ROADMAP.md` | roadmap | `## PHASE N: Name` H2s, task-list body, no per-phase percent (renderer omits the badge) |
| `parse_fl_roadmap` | `client/src/pages/Roadmap.tsx` | roadmap | extracts `productRoadmap` TypeScript data array via brace-counted slicing; phases → modules, items → features |

**Reader-facing copy layer.** Roadmap sources are written for engineers; the
published pages are not. `bin/roadmap-copy.json` holds two per-project rules
applied by `apply_public_copy()` between the adapter and the renderer:
`public_phases` (which phases may be published) and `plain_english` (how each
line reads). Both **fail closed** — an unlisted phase or untranslated item is
dropped, never rendered raw — and drops are reported via
`record_heartbeat(partial_success=True)`, surfacing in `.feeds-heartbeat.json`
as `last_error` without tripping the 48h staleness monitor. A project absent
from the file passes through unchanged (`fantastic-leagues` — its source is
already user-facing). Coverage is enforced two ways, both leak-safe for this
public repo: `TestCopyMapMechanism` (synthetic input, always runs in CI —
proves an unmapped surviving item is reported, never silently kept) and
`TestCopyMapCompletenessLocal` (author-machine-only — reads gitignored
`tests/fixtures/*roadmap*.md` real-source fixtures and fails on any
untranslated item; skips cleanly when the fixtures are absent, e.g. in CI).
Source repos are never modified. Design:
`docs/superpowers/specs/2026-07-21-non-technical-roadmap-copy-design.md`.

**A dropped entry may reach NO output channel (hardened 2026-09-01, `todos/151`).**
Dropped entries carry upstream text *by construction* — suppressing it is the copy
layer's whole purpose — and this repo is PUBLIC, so **Actions logs are anonymously
readable for ~90 days**. Route every report through `_drop_summary()`, which emits
counts and reason prefixes only. The 2026-08-05 fix redacted the committed heartbeat
but left a `print()` of the full lines, justified as "the workflow log … isn't
committed" — true, irrelevant, and live until 2026-09-01: **not committed is not the
same as not public**. Same rule governs exceptions: `main()`'s catch-all records
`type(e).__name__` plus `(slug, doctype)`, never `str(e)`, because a `KeyError` from
`apply_public_copy()` embeds the offending phase name and `check-feed-health.py`
renders `last_error` verbatim into a **public issue body**. Cost accepted: that path
needs a local repro to diagnose. The five drop-reason prefixes are module constants
(`DROP_REASONS` in `bin/update-project-docs.py`) that the emitters *and*
`_drop_summary()`'s classifier both read — they were two hand-kept lists and had
already drifted, leaving four of five reasons reported as `"other"`. **Adding a drop
reason means adding it to `DROP_REASONS`**; `test_every_reason_apply_public_copy_emits_is_classified`
fails otherwise. Note the fix is forward-only — logs already published still hold the
text.

**Currently wired (6 (slug, doctype) entries)** — see `PROJECT_DOCS` in the script:

| Slug | Doctype | Source | Destination |
|------|---------|--------|-------------|
| `aleph` | changelog | `thirstypig/alephco.io-app:docs/changelog.md` | `/projects/aleph/changelog/` |
| `aleph` | roadmap | `thirstypig/alephco.io-app:docs/product/roadmap.md` | `/projects/aleph/roadmap/` |
| `fantastic-leagues` | changelog | `thirstypig/TheFantasticLeagues:docs/changelog.md` | `/projects/fantastic-leagues/changelog/` |
| `fantastic-leagues` | roadmap | `thirstypig/TheFantasticLeagues:client/src/pages/Roadmap.tsx` | `/projects/fantastic-leagues/roadmap/` |
| `judge-tool` | changelog | `thirstypig/thejudgetool:docs/changelog.md` | `/projects/judge-tool/changelog/` |
| `judge-tool` | roadmap | `thirstypig/thejudgetool:docs/PRODUCTION_ROADMAP.md` | `/projects/judge-tool/roadmap/` |

**Changelogs are deferred** — no source `docs/changelog.md` exists in any of the 3 repos today; sync gracefully skips. The in-app changelog is currently the source of truth. Author a `docs/changelog.md` in a source repo (using the heading-line convention below) to opt that project's changelog into sync.

**JT roadmap markers replaced the Done/Planned buckets** — `/projects/judge-tool/roadmap/` previously had hand-curated "Done" and "Planned" `.module` blocks under a "Short-term roadmap" section. Those were replaced with a "Production readiness" section containing markers that the sync overwrites with the live phases from `docs/PRODUCTION_ROADMAP.md`. The Health scorecard, Medium & long term, Risk register, and Findings history sections on the same page stay hand-curated.

**FL roadmap was promoted from external link to internal sub-page** — early scope had an external `Roadmap ↗` link in `.project-nav` pointing at `app.thefantasticleagues.com/roadmap`. After the FL adapter was built, that link became an internal `/projects/fantastic-leagues/roadmap/` link. The external URL still appears INSIDE the FL roadmap page as "View live ↗" — not in nav. Test guard: `tests/test_site_e2e.py::TestFLRoadmapInternalNav::test_external_app_url_not_in_fl_navs` catches any nav regression to the old external href.

**Markers.** Each destination page must contain a `<!-- CHANGELOG-START -->` / `<!-- CHANGELOG-END -->` pair (or `ROADMAP-START`/`-END` for roadmaps). The sync ONLY rewrites content between markers — surrounding `.stats-grid`, `.work-hero`, "Recent releases" headings, etc. stay hand-edited. Same bootstrap rule as `/now`: a missing marker pair makes the cron silently skip that page forever. `tests/test_site_e2e.py::TestProjectDocSyncMarkers` is the CI guard.

**Fail-safe behavior** — per-doc, never crashes the whole script:
- Source file missing → skip + log; no heartbeat written if the feed has never succeeded (prevents day-1 false-positive issues from the staleness monitor). Once a feed has succeeded once, future source-missing errors record `last_error` while preserving `last_success_utc`.
- Markdown parses to zero entries → skip (treated like missing source).
- Markers missing in destination → error + heartbeat (if known).
- Network/PAT failures → handled by `urllib` exception catch in `fetch_file()`; returns None.

**Heartbeat slugs.** `project-docs` aggregate, plus `project-docs:{slug}-{doctype}` per doc (e.g. `project-docs:aleph-changelog`). The staleness monitor's `GUIDANCE` has a `project-docs` entry; per-doc slugs fall through via `_fallback_guidance()` prefix match.

### Adding a project to the sync

See `docs/guides/adding-new-project.md` for the full guide (5 steps + markdown conventions for both changelog and roadmap formats). The conventions are strict but machine-parseable — heading-line metadata, task-list states, and per-project adapter patterns documented with examples.

## Data feeds on /now

The `/now` page is assembled from several independent sync scripts that each write into an HTML block delimited by `<!-- FEED-START -->` / `<!-- FEED-END -->` markers in `now/index.html` (e.g. `<!-- WHOOP-START -->`, `<!-- SPOTIFY-START -->`, etc.). **Don't remove the markers** — they are the replacement targets for the sync scripts.

**What counts as a "feed" (the canonical 6).** A *feed* is a cron-synced block with a staleness heartbeat in `.feeds-heartbeat.json`. There are exactly **6**: `whoop`, `spotify`, `plex`, `gcal`, `mlb`, `fbst` (the two Goodreads feeds were retired 2026-11-17 — see **Books** below). The `projects` / `project-docs*` heartbeats are the per-project TLDR/doc syncs, not data feeds. The **hitlist, bucket list, books, and quotes** are **client-rendered** (books is a sub-feed card inside /07, not its own section) (runtime JSON fetch, no cron, no heartbeat) — count them as sections, not feeds. Use "6 cron-synced feeds" consistently in README + this file.

**Marker boundaries.** `replace_marker()` only writes between `<!-- {FEED}-START -->` and `<!-- {FEED}-END -->`. Date strings, status indicators, or eyebrow lines OUTSIDE markers are never updated by the sync — they freeze on their last hand-edit. Same trap applies to `bin/check-feed-health.py`'s heartbeat-iteration: a retired feed slug's GitHub issue won't auto-close because the slug isn't in the heartbeat dict. See `docs/solutions/integration-issues/marker-boundary-content-staleness.md`.

**Top-of-page "Updated" eyebrow** — the `<!-- PAGE-UPDATED-START -->...<!-- PAGE-UPDATED-END -->` marker inside `.eyebrow` gets refreshed automatically every time *any* feed script calls `write_now_html()` in `_shared.py`. Single source of truth: whatever feed most recently synced sets the top-of-page timestamp. No separate sync script needed.

**Hitlist** (Places I want to eat at) — client-side fetch of `thirstypig.com/places-hitlist.json`. The JSON carries its own `lastUpdated` ISO field; the inline JS in `now/index.html` reads it and renders an `Auto-updated` line. Server-side sync not applicable (CORS locks the fetch to `https://jameschang.co`; won't render on localhost).

**Bucket list** — `bucketlist.json` lives at the repo root and is rendered client-side in two places: top 5 todos on `/now/` (rendered by `now/now.js`) and the full list at `/bucketlist/` (rendered by `bucketlist/bucketlist.js`). Order in `items[]` is the priority order. Edited via `thirstypig.com/admin/` (writes via the GitHub Contents API). No top-nav link — only path in is the "see the full list →" link from the /now teaser. Spec for the admin: `docs/bucketlist-admin-spec.md`.

**Books** (`/07` "reading" sub-feed, since 2026-11-17) — `books.json` at the repo root (`{last_updated, reading[], read[]}`, each book `{title, author, url?}`; `url` must be `https://` — use Goodreads `/book/show/` links, since `/review/show/` now redirects logged-out visitors to sign-in), rendered by a `// Books —` IIFE in `now/now.js` into `#reading-books` with the same p/ul/li/`.when` markup the old sync emitted. **Hand-edit it** when you start or finish a book and bump `last_updated`. It replaced the Goodreads RSS sync because Goodreads stopped serving public shelf RSS (404 for every account tested, including user #1) around 2026-10-27, after which the sync wrote its empty placeholder and /now read "Nothing on the shelf" for three weeks — silently, since the staleness monitor is paused. Tests: `tests/test_site_e2e.py::TestBooks`.

**Quotes** (`/12` section) — `quotes.json` at the repo root, rendered client-side by `now/now.js` into `<section id="quotes-section">` as a grid of equal-size cards (`.nb-quote-card`). Clicking a card opens the shared native `<dialog id="quote-modal">` (`.nb-quote-modal`, seeded in `now/index.html`) populated via `textContent` (XSS-safe) with the full quote, original + translation for bilingual entries, source, and a provenance `note`. Same silent-fail pattern as bucket list/hitlist (`.remove()`s its section on fetch error/empty). The IIFE hardcodes the section number `/12` (client-rendered sections continue past the static `/01`–`/09`: hitlist `/10`, bucketlist `/11`, quotes `/12`). Item schema: `{id, text, source}` required + optional `original, lang (zh/la/fr), translation, note, category (idiom/film/literature/proverb/latin/philosophy/poem)`. **Collections + poems** — an item may carry `title` (card headline + modal heading) + `entries[]` (array of strings): one card that expands into a module listing many quotes (e.g. a "Bruce Lee" box of 18 reflections, an "Ed Catmull" box). `category:"poem"` (e.g. Kipling's "If—") renders `entries[]` as line-break-preserving stanzas (`white-space: pre-line`) instead of a numbered list; for a poem each `entries[]` string is a stanza with `\n` line breaks. `text` is the card teaser for titled items. CSS in `notebook.css` (`.nb-quote-grid`/`-card`/`-card--collection`/`-modal`/`-list`/`-poem`). All quotes are **external** with verified attributions; every quote carries a `source` (use `"Source unknown"` rather than omitting), and collection boxes exclude misattributed lines (noted in the item's `note`). Tests: `tests/test_site_e2e.py::TestQuotes`. Design spec: `docs/superpowers/specs/2026-06-02-now-quotes-section-design.md`. Reusable pattern + gotchas (section numbering, bootstrap, XSS, silent-fail): `docs/solutions/integration-issues/client-rendered-json-section-on-now.md`.

**Detail cards + shared popup** (`/09 people i follow` + `/06 off the clock` top list) — these are **server-rendered** (hand-curated, not feeds), each item a `.nb-detail-card` containing a `.nb-detail-trigger` `<button>` (name + role tag), a visible `.nb-detail-links` row, and a `<template>` holding the full detail (name + body + links). A single shared `<dialog id="detail-modal">` (reuses `.nb-quote-modal` styling) is populated by a `now/now.js` IIFE that **clones** the clicked card's template into the modal body (`tpl.content.cloneNode(true)` → `replaceChildren`) — preserves `<em>`/links, XSS-safe, no `innerHTML`. CSP forbids inline `onclick`, so the wiring must live in `now.js`. To add a card: drop a `.nb-detail-card` (trigger + links + `<template>`) into the grid — no JS change needed (the IIFE binds all `.nb-detail-trigger`s). CSS: `.nb-detail-grid`/`-card`/`-trigger`/`-name`/`-tag`/`-links` + `.nb-detail-modal-name`/`-body`/`-links`. Tests: `tests/test_site_e2e.py::TestDetailCards`.

**Activity-first project cards + active/back-burner classification** (`/01` + `/02` sections) — `bin/update-projects.py` runs daily at 6 AM PT (13:00 UTC) via `.github/workflows/projects-sync.yml` and rewrites BOTH the per-section eyebrow text and the project cards. Markers are `<!-- ACTIVE-EYEBROW-START -->` / `-END`, `<!-- ACTIVE-PROJECTS-START -->` / `-END`, and the matching `BACKBURNER-*` pair. Each card has nested `<!-- TLDR-{slug}-START -->...<!-- TLDR-{slug}-END -->` for the body content. **Classification rule:** a project is "active" if its most recent GitHub event across all `shipping_repos[]` is within `ACTIVE_THRESHOLD_DAYS = 7` (strict less-than; an event exactly 7 days old falls to back-burner). Projects with no events go to back-burner.

**`pin` override (added 2026-08-05).** The recency rule answers *"was this touched recently?"* — but the section headings claim something stronger, *"am I still building this?"* Those diverge for a maintenance-mode project that gets frequent content edits. An optional `"pin": "active" | "backburner"` in `bin/projects-config.json` skips the recency rule for that slug and forces its section. First and only user today: `family-sites`, which would otherwise be promoted to active every time a family site's copy is edited. **Do not fake this by emptying `shipping_repos[]`** — that also kills the card's "shipped" line and lies about the data; the pin keeps the activity box live while overriding only the section. An unrecognized pin value (`"back-burner"`, a typo) is logged to the cron log and falls through to recency rather than crashing; `TestLoadConfig::test_config_pin_values_are_all_recognized` catches it in CI, where it's loud. Constants `PIN_ACTIVE` / `PIN_BACKBURNER` / `VALID_PINS` live in `bin/update-projects.py`. The map is built by `pins_from_config()`, which keys on **presence** of the `pin` key rather than truthiness — an inline `if p.get("pin")` would silently drop `"pin": ""` and exempt exactly the likely typos from the fail-loudly contract. **A pinned back-burner project also sorts to the BOTTOM of its section** via `pin_backburner_last()`: recency ranking is meaningless for a project pinned precisely because activity doesn't describe it, and without this the most frequently pushed pinned project wins the section's most prominent card. **Call order matters** — `pin_backburner_last()` must run before `pin_self_last()` so jameschang-co keeps the absolute last slot; there is a test pinning that. Tests: `tests/test_projects.py::TestProjectPinning`, `TestPinsFromConfig`, `TestPinBackburnerLast`, `TestConfigPinsReachTheClassifier`.

**Housekeeping rules — what does NOT count as shipping (added 2026-09-01, `todos/148`).** The recency rule counts any Push/PR/Release, so one chore mirrored across every repo used to promote four or five projects at once. Two named, tunable rules in `bin/update-projects.py`, both applied inside `parse_events()` so `most_recent_event_time()` and `events_for_project()` read the same filtered dict and **cannot disagree** (a card reading back-burner while displaying a recent commit was the trap). **`BOT_ACTORS`** (`github-actions[bot]`) — `actor.login` is already in the events payload, so it costs no fetch and cannot misfire; bots are dropped BEFORE enrichment so the `MAX_COMMIT_ENRICHMENTS` budget goes to real commits. It affects exactly **one** repo: `jameschang.co` is the only one a bot pushes to (29 of its last 30 events), a no-op everywhere else. **`CHORE_PATTERNS`** (`port[\s\-_]*registry`) — deliberately narrow; a `chore:` prefix filter provably drops real work (see `todos/148`'s table). The separator class is load-bearing: the chore appears as "port registry" in a subject and "port-registry" in a merge branch name. Enrichment is lazy, so extra fetches happen only when a chore is actually in front. **`jameschang-co` carries `"pin": "active"`** as a direct consequence — filtering bots leaves its feed 29/30 empty with human pushes buried past the API window, so recency stops describing it. **Known limit:** a push is judged by its HEAD commit alone (`payload.commits[]` is empty from the events API even for public repos), so a push that shipped real work and ended with a chore reads as a chore; accepted because the fan-out this targets arrives as its own single-commit push. Tests: `tests/test_projects.py::TestHousekeepingRules`, `::TestSelfRepoPin`.

**Card format** (`.nb-proj-card`, added 2026-06-04): activity-first layout — the most recent shipped commit appears BEFORE the description so returning visitors see the delta without scanning prose. Each card has: (1) project name + domain, (2) status badge (`<span class="nb-proj-badge nb-proj-badge--{status}">`) with an inline Tabler SVG icon + "Status · Maturity" label (e.g. "Shipping · Beta", "Live · Private", "Blocked · Alpha"), (3) `.nb-proj-activity` inset with the most recent GitHub event link + live-relative timestamp (or `.nb-proj-activity--empty` if no recent events), (4) one-sentence description, (5) an optional `.nb-proj-links` row for a card standing in for several live sites, (6) "next up" line. Badge CSS tokens: `--color-border-info` (blue/shipping), `--color-border-success` (green/live), `--color-border-warning` (amber/blocked) — all defined in `notebook.css` with light/dark variants. Active section uses `.nb-grid-1` (full-width); back-burner uses `.nb-grid-3` (3-column responsive). Grid containers carry `id="proj-active"` and `id="proj-backburner"` for the opt-in JS layer.

**Config** at `bin/projects-config.json` — `{slug, repo, name, url, url_label, status_badge, maturity, desc, next_up, roadmap_items[], shipping_repos[], pin?, links?[]}` per project. `links[]` (`{label, url}` pairs) is optional and exists for a card that stands in for **more than one** live site — the name link handles the single-product case, so without it a grouped card can only name its domains as unclickable prose. Entries whose URL fails `safe_url()` are dropped rather than rendered dead. Rendered as `.nb-proj-links` after the description, reusing `.nb-proj-domain`'s mono/11px/accent tokens. `status_badge` is a plain word (`shipping` / `live` / `blocked` / `shipped`). Icons: shipping → code, live+public → globe, live+private → lock, blocked → clock, **shipped → check** (added 2026-08-05; `shipped` previously fell through to the code glyph meaning "actively shipping", one letter from its opposite). `shipped` deliberately has **no** `.nb-proj-badge--shipped` CSS modifier — notebook.css comments the base rule as "base (neutral/shipped)", so it falls through to neutral on purpose. `maturity` is `alpha` / `beta` / `public` / `private`. `desc`, `next_up`, and `roadmap_items` are editorial prose written in config — **the script no longer fetches CLAUDE.md from source repos** for the /now cards (that fetch was removed 2026-06-04; `extract_tldr()` and `_render_markdown_inline()` remain in the file as dead code for test backward-compatibility). **13 projects** currently configured: aleph, fantastic-leagues, bahtzang-trader, judge-tool, tabledrop, tastemakers, thirsty-pig, ktv-singer, jameschang-co (self-classifying), family-sites (one grouped card for five personal sites built for family — shengchangmd, minmeychang, jarrenchang, tobinchang, rhyschang; added 2026-08-05, `pin: "backburner"`, blank `url`/`url_label` so the name renders as `href="#"`), vouch (trust-first student-mentor platform; added 2026-07-01, no live URL yet so `url`/`url_label` are blank — back-burner until the private `thirstypig/vouch` repo emits a Push/PR/Release event), tip (voice app for rehearsing a dreaded conversation against an AI counterpart, then getting scored on how you steered it; added 2026-07-10 as **spar**, renamed to **TIP** 2026-08-04 when the source repo became `thirstypig/TIP` — private, deployed at `tip.bahtzang.com`), pasadenaworks (Astro marketing site for a small-business consultancy in Pasadena; added 2026-09-01, live and public at `pasadenaworks.com`, so `live` + `public` → globe icon. Its `shipping_repos[]` carries a SECOND repo, the private `thirstypig/property-page`, whose password-gated pages are served from `pasadenaworks.com` subdomains — the card folds that work in as activity while publishing nothing about it. **Deliberately no `links[]` and no mention in `desc`:** that repo's README holds a live gate password, a Cloudflare account + KV namespace ID, and identifiable property addresses, and `bin/projects-config.json` is committed to this PUBLIC repo, so anything written here publishes twice — config and rendered HTML. `TLDR_FETCH_TOKEN` was granted `property-page` on 2026-09-01 (21 repos, Contents+Metadata read-only). **STANDING CONSTRAINT — commit messages in `thirstypig/property-page` are PUBLISHABLE.** `parse_events()` enriches the newest push per repo by fetching `/repos/{repo}/commits/{sha}` **with the PAT** and rendering the message's first line as the card's link text on the public /now page. GitHub strips private-repo payloads from the events endpoint; this enrichment fetches them back. So whenever property-page's newest push is more recent than pasadenaworks', its commit subject and a link naming the private repo appear on jameschang.co. This is pre-existing behaviour for every private card (`alephco.io-app`, `thejudgetool` both publish subjects today) — **accepted deliberately on 2026-09-01** after weighing removal (drop the repo from `shipping_repos[]`) and per-repo enrichment suppression. The cost of the choice is that it is enforced by memory, not by code: **write property-page commit subjects as if they are public, because they are.** No addresses, no gate passwords, no client names in a commit subject line. Nothing else about that repo is published — no `links[]`, no mention in `desc`.) **Renaming a source repo breaks classification (now detected, 2026-08-05):** GitHub redirects `/repos/{old}/events` to the new name, so the fetch still returns 200, but the payload stamps `repo.name` with the NEW name while `most_recent_event_time()` looks events up by the config string — a key miss reads as "no events" and the project falls to back-burner. When a repo is renamed, update `repo` + `shipping_repos[]` here in the same change. `repo_key_mismatch()` now compares the configured string against the name GitHub actually filed the events under and, on any difference, logs a warning and records it via `mismatch_heartbeat_kwargs()` → `record_heartbeat(partial_success=True)`, so it surfaces in `.feeds-heartbeat.json` as `last_error` without false-tripping the 48h monitor. Two deliberate choices: the comparison is **exact** (the invariant is "does the config string match the key `parse_events` files under", so a case-only drift is reported too), and the mismatch is **report-only, never self-healed** — re-keying to the returned name would keep the card correct and thereby remove the only pressure to fix the config. Blind spot: a repo with zero events carries no name to compare, so a rename on a genuinely quiet repo is undetectable — acceptable, since back-burner is the right answer for it anyway. Tests: `tests/test_projects.py::TestRepoKeyMismatch`. **Required GitHub Secret:** `TLDR_FETCH_TOKEN` (fine-grained PAT with read access to every private `shipping_repos[]` entry — needed for per-repo events, not CLAUDE.md). **Events are fetched per-repo** via `/repos/{repo}/events`; a single repo's failure is isolated (`[]`), never fatal. Fail-safe: missing markers → heartbeat error + bail without modifying the page. **Config as source of truth:** All fields (`desc`, `next_up`, `roadmap_items`) are sourced from config and regenerated on each cron run — hand-edits to the HTML output are overwritten. See `docs/solutions/integration-issues/cron-script-config-driven-content-rendering.md` for the pattern and prevention strategies.

**⏸ PAUSED 2026-11-05 by choice:** the site isn't mission-critical and James doesn't want its alert emails, so `feeds-staleness-check.yml` is disabled (`gh workflow disable`; re-enable with `gh workflow enable feeds-staleness-check.yml`) and the open `feed-stale` issues were closed. Feed outages are silent until it's re-enabled — don't turn it back on unasked.

**Feed staleness monitor** — `bin/check-feed-health.py` runs every 6 hours via `.github/workflows/feeds-staleness-check.yml`. Opens a GitHub issue (labeled `feed-stale`) when a feed's `last_success_utc` is older than 48h and auto-closes it when the feed recovers. **It does NOT comment on an already-open issue** — that branch only prints; the docs claimed otherwise until 2026-08-05. One issue is the whole signal, with no escalation. **A `last_error` on a feed whose `last_success_utc` is fresh is purely passive** — the monitor gates only on age, and `partial_success=True` refreshes the timestamp, so such a note is *structurally guaranteed* never to alert. It is visible only by reading `.feeds-heartbeat.json`. Issue body includes feed-specific actionable guidance (e.g. "run `./bin/whoop-auth.sh`" for WHOOP). GitHub emails you on issue creation via repo subscription. **Transient GitHub API errors** (5xx, gateway timeout from `gh issue list`) are caught and result in `sys.exit(0)` — the next scheduled run catches any genuinely stale feeds. Non-transient errors (e.g. 401 auth failure) still propagate and fail the workflow.

**Heartbeat-correctness invariant (added 2026-07-10):** a sync script must record a *success* heartbeat only on a path it can prove was reached with real upstream data — **never** on a no-op/"nothing changed" path that a swallowed HTTP error could also reach, or the monitor goes blind (a 403 masquerades as "healthy but quiet"). `update-spotify.py` + `update-whoop.py` set an `_api_error` flag in `api_get`'s `HTTPError` branch and bail before the heartbeat; `update-projects.py` tallies `_events_ok`/`_events_err` and bails only on the *systemic* case (zero ok, ≥1 err — a dead `TLDR_FETCH_TOKEN`). When adding a feed, verify no success-heartbeat path runs after a swallowed fetch error. Full write-up: `docs/solutions/integration-issues/feed-heartbeat-on-noop-path-hides-upstream-api-failure.md` (and `spotify-development-mode-lockdown-strands-personal-app-feed.md` for the Spotify vendor-policy root cause).

- **WHOOP** — daily via `.github/workflows/whoop-sync.yml`. Refresh token stored **encrypted in the repo** (`.whoop-token.enc`), decrypted at runtime with a GitHub Secret passphrase (`WHOOP_TOKEN_KEY`), re-encrypted + committed each run. This avoids needing a PAT for `secrets: write`. Full write-up in `docs/solutions/integration-issues/oauth2-refresh-token-rotation-encrypted-committed-file.md`. **Required GitHub Secrets:** `WHOOP_CLIENT_ID`, `WHOOP_CLIENT_SECRET`, `WHOOP_TOKEN_KEY`.
- **Spotify** — **disabled 2026-10-24** (runs were failing; Spotify dev-mode lockdown). Workflow renamed to `.github/workflows/spotify-sync.yml.disabled` — rename back to `.yml` to resume. The `spotify` heartbeat entry was removed so the staleness monitor's orphan pass auto-closes its `feed-stale` issue; the `/now` block between the `SPOTIFY-*` markers was replaced with a hand-written "Spotify feed paused." line (the heading and favorite podcasts stay); re-enabling the workflow overwrites it on the first run. Previously: every 30 minutes via `.github/workflows/spotify-sync.yml`. Refresh token stored in plain text as a GitHub Secret (`SPOTIFY_REFRESH_TOKEN`); the script writes `.spotify-state.json` to remember the last-seen podcast episode so the now-playing block doesn't flap when playback pauses. The 30-min cadence is tuned to maximize podcast capture rate — Spotify's `recently-played` endpoint is tracks-only in practice, so the only reliable way to catch a podcast is to poll `currently-playing` often enough to snapshot it mid-listen. Content-hash cache makes no-op runs free. **Required GitHub Secrets:** `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REFRESH_TOKEN`.
- **Trakt** — **disabled 2026-04-28**. Workflow renamed to `.github/workflows/trakt-sync.yml.disabled` (preserved for re-enable; rename back to `.yml` to resume). Trakt was dropped from /now along with Letterboxd because the noise-to-signal ratio wasn't paying for itself. The `update-trakt.py` script and tests are kept in place. Token (`.trakt-token.enc`) and Secrets (`TRAKT_CLIENT_ID`, `TRAKT_CLIENT_SECRET`, `TRAKT_TOKEN_KEY`) are still in the repo / GitHub.
- **Plex** — every 6 hours via `.github/workflows/plex-sync.yml`. Static token (no rotation). Connects via Plex relay URL. **Required GitHub Secrets:** `PLEX_URL`, `PLEX_TOKEN`.
- **Google Calendar** — hourly at `:00 UTC` via `.github/workflows/gcal-sync.yml`. Fetches a public iCal feed (the calendar's "Get a secret address in iCal format" URL — secret-by-obscurity), parses VEVENTs with a hand-rolled stdlib parser (no `icalendar` pip dep), filters to events from today forward, sorts ascending by full PT datetime (so a 3 PM event renders before a 5 PM event on the same day; all-day events sort as midnight), groups consecutive events sharing the same first 3 word-tokens (regex `\w+`, case-insensitive) into one card with a spanning date range — so MINI Takes The States' 5 separate calendar entries collapse to one "oct 2–4" card titled "Mini Takes The States" — and caps at `MAX_UPCOMING = 20` post-grouping. Renders into two markers: `<!-- GCAL-EYEBROW-START -->` / `-END` (the section subtitle "via google calendar · auto-updated … · N upcoming") and `<!-- GCAL-START -->` / `-END` (the cards themselves). Each card carries `data-cal-end="YYYY-MM-DD"` so `now/now.js` auto-prunes past events client-side as a backstop. The fetch never logs the URL on error — just the exception class. **Required GitHub Secret:** `GCAL_ICAL_URL`.
- **Public feeds** (MLB Stats API / Dodgers, The Fantastic Leagues / FBST standings) — every 6 hours via `.github/workflows/public-feeds-sync.yml`. All unauthenticated; no secrets needed. Handled by `bin/update-public-feeds.py`. **Open trap:** a builder returning `None` (fetch failed) makes the loop splice its `fallback` placeholder over the last good content — unlike Plex, which preserves it. That is what blanked Goodreads for 3 weeks; MLB + FBST still do it. See the "Sibling trap" section of `docs/solutions/integration-issues/feed-heartbeat-on-noop-path-hides-upstream-api-failure.md`. GitHub events moved into `bin/update-projects.py` as per-project shipping lists. **Letterboxd was dropped 2026-04-28** along with Trakt — the `letterboxd_block()` function is preserved in the script in case it's revived, but the marker pair was removed from `now/index.html` and the entry in `feeds[]` was trimmed.

### Adding a new data feed

See `docs/guides/adding-new-feed.md` for the full checklist (8 steps covering markers, CSS, Python fetchers, OAuth setup, heartbeats, and CSP). Also documents the current 8 canonical feeds and their configurations (secrets, cadence, token storage patterns).

### Cron-script architecture & design patterns

See `docs/guides/cron-scripts-architecture.md` for comprehensive guide covering:
- Architecture overview (fetch → parse → splice → sync → heartbeat)
- API-driven vs config-driven distinction (why `update-projects.py` is unique)
- Marker-based HTML templating + bootstrap rule (12 markers since the Goodreads pair was retired 2026-11-17)
- Content volatility & idempotency testing (preventing false commits)
- Config-as-source-of-truth pattern (hand-edits inside markers are deleted next run)
- Debugging scenarios (feed stale, marker missing, sync failed)
- Common gotchas (silent marker failure, forgetting strip_volatile, hardcoded constants)

Audit result (2026-06-25): All 6 active cron scripts reviewed. No additional config-driven traps found beyond `update-projects.py` (now fixed). All markers verified (14 total, properly paired, 100% script coverage). API-driven scripts safe by design.

## Third-party fetches on /now/

The Places-I-want-to-try section fetches `https://thirstypig.com/places-hitlist.json` client-side. CORS is locked to `https://jameschang.co`, so the section won't render on `localhost` (expected). Graceful-fail pattern: on fetch error or empty list, the `<section id="wishlist-section">` is `.remove()`'d — no empty shell visible.

## Agent-native conventions

- **Never commit without the user's "go" / equivalent intent.** The user drives cadence.
- **Never touch `.whoop-token.enc` manually** unless running `bin/whoop-encrypt.sh`. The GitHub Action is the sole writer.
- **Never delete files in `docs/solutions/` or `todos/` during review** — those are institutional knowledge, protected artifacts.
- **When modifying HTML structure**, also audit the print stylesheet and any JSON-LD/meta tag that references specific claims (meta description, OG description).
- **When changing CSS tokens**, screenshot both light and dark mode headlessly (see `/tmp/jc-shots/` pattern).

### File storage conventions

- **Screenshots for docs:** → `docs/screenshots/{purpose}/` with a README explaining what they document
- **Working/draft docs:** → `docs/archive/` or ephemeral (never root level)
- **Testing artifacts:** → `.gitignore` (auto-regenerated on test runs)
- **PDFs:** Only commit current versions (e.g., `resume.pdf`). Delete dated versions (e.g., `James_Chang_resume_April2026.pdf`).
- **Root directory:** Code, config, and live assets only. No drafts, no screenshots, no stale versions.

### Folder hygiene & maintenance

**Pre-commit safeguards:**
- `.git/hooks/pre-commit` blocks accidental commits of junk files (see blocklist in hook) **and runs the full test suite** (~3s; bypass with `SKIP_TESTS=1 git commit`). The test gate was added 2026-08-05 — this file and a solution doc had both claimed it for months while the hook was a filename blocklist only.
- `.gitignore` covers all build artifacts, OS junk, and working documents
- **`.gitignore` is version-controlled; the hook is NOT** — `.git/hooks/` is never tracked by git, so a fresh clone has no hook and the earlier "distribute via git clone" claim here was wrong. **CI is the real enforcement point**; the hook is a local fast-fail. Re-create it by hand after cloning, or point `core.hooksPath` at a tracked directory if this ever needs to be shared.

**Quarterly audit** (run every ~3 months to prevent drift):
```bash
# 1. Check file count trend
git ls-files | wc -l

# 2. Check root clutter
find . -maxdepth 1 -type f | wc -l

# 3. Scan for dated files (potential stale versions)
find . -maxdepth 1 -type f | grep -E '[0-9]{4}-[0-9]{2}'

# 4. Verify repo size hasn't exploded
du -sh .
```

**Red flags** (cleanup triggers):
- Root files > 40 (target: ~35)
- Total repo size > 100 MB
- PNG/PDF files modified today but not referenced in code
- Anything with a date in the filename (often superseded versions)

### Cross-repo PAT trade-off

**Cross-repo PAT trade-off.** The bucket list admin lives on `thirstypig.com/admin/` but writes to this repo via the GitHub Contents API. The PAT is shared across `thirstypig-blog` and `jameschang.co` (see commit `d64bdb85` on thirstypig) so one paste covers both managers. Trade-off: an XSS or supply-chain compromise in the Tina admin context now mutates BOTH repos. Mitigations: (a) PAT scope must be `Contents: Read+Write` only, never `repo`; (b) rotate every 90 days max (calendar reminder); (c) sessionStorage clears on tab close; (d) admin-side CSP and Google Maps SDK pinning are tracked in todos/129 and todos/136. The decision to share keys was a deliberate UX call — splitting back is the alternative if the trade-off ever stops feeling worth it.

## Local preview

```bash
python3 -m http.server 3090
# open http://localhost:3090/
```

For screenshotting with a forced theme, temporarily write `index.html` with `<html data-theme="light">` or `data-theme="dark">` baked in (OS preference otherwise leaks through to headless Chrome).

**Running feeds locally:** copy `bin/.env.example` to `.env` (or set the vars in your shell) and run `python3 bin/update-{whoop,spotify,plex,projects,public-feeds}.py`. For `bin/check-feed-health.py` use `DRY_RUN=1` so it doesn't open / close real GitHub issues.

## Analytics

**Google Analytics 4** is installed on all pages (measurement ID `G-B3HW5VBDB3`, added 2026-04-20). CSP headers include `googletagmanager.com` (script-src + **img-src**, the latter added 2026-04-28 after browser-testing surfaced silently-blocked GA4 measurement pixels), `google-analytics.com` (img-src), and `*.google-analytics.com *.analytics.google.com` (connect-src). The GA4 snippet is placed before `</head>` in every HTML file including callback pages.

## WCAG contrast compliance

The original WCAG AA audit (2026-04-16) was done against `styles.css`'s `--accent: #993524` and `--muted: #4a5568` — those tokens were retired with the 2026-04-27 notebook cut-over. Current notebook.css tokens (`--accent: #2f5d3a` forest-green light / `#d88a54` coral dark, `--dim: #6a6352` light / `#8a8a76` dark) ship with the design and inherit the audit framework. See `docs/solutions/accessibility/wcag-contrast-light-mode-accent-muted.md` for the original audit history and the contrast formula.

**When changing color tokens**, re-run the WCAG contrast check on both `--bg` and `--surface` composited surfaces. Both light and dark variants must clear AA (4.5:1).

## CSP notes

CSP is delivered via `<meta http-equiv="Content-Security-Policy">` in all HTML files. **Do not add `frame-ancestors`** — it's ignored in meta tags (only works via HTTP headers) and logs a console error. GitHub Pages does not support custom HTTP response headers, so `frame-ancestors` protection is not available on this host.

## Lighthouse baseline (2026-04-16)

Performance: 100 | Accessibility: 100 | Best Practices: 100 | SEO: 100. Total page weight: 78 KB. Zero layout shift, zero blocking time. Cache lifetime scores are capped by GitHub Pages' `max-age=600` — this is a platform constraint, not a code issue.

## Known outstanding items

All code-review findings from four reviews (initial, 2026-04-18 full-repo audit, 2026-04-29 whole-repo audit, 2026-05-05 cross-repo-admin sweep) have been resolved or deferred with a documented work log. See `todos/*` for the full history — **151 files: 149 resolved (61 `complete` + 88 `done`), 2 discarded, 0 pending** (`todos/148` chore-commits-promote-projects — reviewed + deferred 2026-08-04, re-reviewed + still deferred 2026-08-05 now that the `pin` override absorbs the family-site fan-out case; `todos/149` repo-rename silent misclassification — **resolved 2026-08-05**, config fixed 8/04 plus the `repo_key_mismatch()` detector built 8/05; `todos/150` — the two untested mirrors left open by the 2026-08-05 audit — **resolved 2026-09-01**: `admin/docs` gained the disk-vs-index parity test it was the only root missing (`test_every_admin_doc_on_disk_is_indexed`, verified by stripping a real PRD's `type:` line and watching it go red), and `now/project-cards.js` was **deleted** rather than repaired — it was referenced by zero HTML and zero JS, its auto-render had been commented out for ~3 months, and its array carried a phantom `wcrn` while missing four real projects, so activating it as documented would have rendered a project that does not exist and dropped four that do. A fallback nobody renders and no test covers is a trap with instructions attached; `todos/151` — the 2026-08-16 P1 public-Actions-log disclosure, **resolved 2026-09-01**). **Filename status must match the `status:` field inside** — `todos/146` + `147` were named `*-pending-*` while carrying `status: complete`, which made `ls todos/ | grep pending` lie; renamed 2026-08-04. As of 2026-07-13 all code-review + audit items are resolved: the last open item `todos/147` (the quarterly `docs/solutions/` audit) was re-run across all 21 solution docs and its drift fixed this session. (`todos/146` — snapshot-banner asymmetry on the JT `roadmap/` + `changelog/` sub-pages — was resolved 2026-06-25 via commit `5292f04`.) The former long-pending item (`todos/129`) — admin-side CSP for the Tina shell on thirstypig.com — was resolved via Vercel HTTP headers in `vercel.json` (CSP + X-Frame-Options on `/admin/*`), which survives `tinacms build` unlike a meta tag approach. The 2026-04-29 sweep is captured in `todos/089-120`; the 2026-05-05 sweep in `todos/121-136`. Matching solution docs: `docs/solutions/integration-issues/relative-time-html-defeats-content-changed-cache.md`, `docs/solutions/integration-issues/cross-repo-admin-via-github-contents-api.md`, `docs/solutions/integration-issues/marker-boundary-content-staleness.md`, `docs/solutions/integration-issues/per-project-adapters-for-heterogeneous-roadmap-sources.md`.

## Admin area + portfolio docs hub

A private-ish `/admin/` area (footer "login" curtain → gated page). **It is a curtain, not a lock** — the repo is public and GitHub Pages can't authenticate, so the password is stored only as a SHA-256 hash and everything on `/admin/` is effectively public. **Binding rule: `/admin/` holds public-safe content ONLY** — nothing that isn't already public in this repo, and never secret *values*, expiry dates, or the encrypted registry (those belong in the encrypted/local registry track, never a public page). Env-var *names* that already appear in committed docs are fine; the guard test matches assigned values, not mentions. **Amended 2026-09-30:** James chose to publish the cockpit snapshot (hours, spend, folder names, goals) here as-is — see the next paragraph for exactly what that covers and the two carve-outs; secrets, session titles and prompts remain forbidden. The portfolio board (`admin/portfolio.js` + `admin/portfolio.json`) is the first panel.

**`/admin/` IS the cockpit (merged 2026-09-30, redesigned the same day).** 2/3 work column: `/01 decide · /02 portfolio · /03 goals`; 1/3 status column: `/04 health · /05 time · /06 money · /07 ideas`. On a phone (≤960px) it is one column ordered decide → health → portfolio → goals → time → money → ideas (CSS `order` under the `/* cockpit phone order */` block; `display: contents` on the two columns). Every section is a `<details class="nb-cockpit-sec" data-sec=…>` (closed ones remembered in `localStorage`, try/catch — `admin/admin.js`), and a collapsed **"How to read this page"** guide (`#cockpit-guide`) under the title defines every number — **add a glossary entry when you add a number** (`test_how_to_read_guide_explains_every_number`). **/01** decisions are words + severity (`scope creep · high|medium`, from the cockpit) and a G links to `#goals-<slug>`. **/02** shows **all 13 projects** in collapsible active / parked groups, sorted worst-first: a red/amber/green dot with its reason (computed by the cockpit — `cockpit/rag.py`, thresholds `RAG_*` in `rules.py`; parked projects read grey "parked" unless their review is within 14 days), on-goal % split major/minor, creep, share/target, API-eq budget, ▲▼ trend vs **7 days ago** (`cockpit/trend.py`, not vs the previous 3h snapshot — those deltas are ~always zero), and a **details** row carrying what used to be `/04 project notes` (bet · notes · stage from `portfolio.json`, next, next decision / stop criteria / review by shown as "not set" when empty). `admin/portfolio.js` was deleted. The page renders an older snapshot without `rag`/`prev`/tier fields (neutral dot, "–"). **/04 health** has an **expected-down** state: `KNOWN_DOWN` in `admin/health.js` (spotify) renders grey with its reason and sorts last — **remove the entry when the feed is fixed**. RAG amber uses its own `--rag-amber` token because dark `--warn` and `--danger` are nearly the same coral. **Money ledger (`/06`, added 2026-09-30).** Real revenue + costs per project per month live in `admin/money.json`, entered on `/admin/` (`admin/money.js`) — James decided real money appears on the page. The file is readable without the curtain, so the schema is deliberately narrow: revenue = `{type, usd, for?}` with `type` from a **closed vocab** (`REVENUE_TYPES`: client work · subscription · one-off · other) and `for` an optional **client CODENAME or reason** (≤30 chars, `@` rejected — James chose codenames over real names on 2026-09-30, e.g. the PW sub-project codenames); costs = `{type, vendor ≤40 chars, usd}` with `type` from `COST_TYPES` (hosting · domain · software / subscription · AI / API · contractor · ads / marketing · other). Never real client names, invoice numbers or account IDs. `TestAdminMoney` pins the schema and that both page vocabs match it. A prominent **"+ add revenue or a cost"** button opens the project picker. The portfolio budget column shows this month's net (PT month); "≈ $/h" divides it by the 28-day hours and says it's rough. Stripe can later write the same file. **Ideas (`/07`)** live in `admin/ideas.json` (`{seq, ideas:[{id i<N>, text ≤200, project slug|"", status new·exploring·parked·promoted·dropped, added, source?}]}`), edited on `/admin/` (`admin/ideas.js`) — promoted/dropped fold away, and each piece of the cockpit's *unregistered work* gets **"→ save as idea"**. The Mac's cockpit reads the file on every build (`cockpit/ideas.py`) and its local "add idea" appends to it; `cockpit.publish` commits it when dirty (with goals). All three editors save through **`admin/gh.js`** (`window.jcGh`: token in `sessionStorage`, fetch → apply staged edits → PUT, one refetch-and-replay on 409/422) — add a third editor by giving it a pure `applyOp` and calling `jcGh.save(path, mutate, message)`; the API URL lives only there. **Validation errors go through the editor's `say()`, never `render()`** — a re-render rebuilds the forms and wipes what was typed (it silently lost a money entry in testing). **Goals** live in `admin/goals.json` in this repo — the one source of truth (changed 2026-09-30). Each goal has an optional `tier`: `major` (the point of the project) or `minor`; missing = major. On-goal % splits by tier (a prompt serving both counts major); **creep ignores tier**. The `/03` editor covers **every** project (parked too), read-only until that project's **edit** toggle is on. Two writers: the `/03` editor on `/admin/` (`admin/goals.js` — add / edit / remove, each with a tier, saved as one commit through `admin/gh.js`) and the Mac CLI `python3 -m cockpit.goals set|rm|list`. **Edit keeps the goal's `id`**, so its prompt count carries over — remove + add would reset it. The cockpit reads the file on every publish, so counts refresh within 3h. `admin/index.html` alone adds `https://api.github.com` to `connect-src` (exempted from the CSP parity test, pinned to exactly that origin). **creep = new-scope asks that serve no goal** (rules in `cockpit/rules.py`), and a `G` decision fires at ≥50% with ≥5 asks. Only counts are published — prompts never leave the Mac. Decide/time/money/ideas render (`admin/cockpit.js`) from `admin/cockpit.json` — a snapshot the **private** `~/Projects/cockpit` computes from Claude Code transcripts on James's Mac and pushes via `python3 -m cockpit.publish` (launchd `co.jameschang.cockpit.publish`, every 3h while awake; commits only that file). **Published as-is by James's explicit decision** — hours, API-eq spend, folder names, ideas are public in this repo. Two carve-outs enforced by `cockpit.publish.snapshot()` AND `TestAdminCockpit` here: **session titles** (Claude-written per-session summaries — could carry client/patient/credential context) and **local paths** (`paths`/`copy_cmd`; would name `property-page`) — and since 2026-11-05 also unregistered-work `candidates[].path` + C-decision `id`/`target`, published as folder names only via `_folder()`, which also strips Claude-encoded scratchpad keys (`-Users-<name>-…`, no slash) and fails closed to `unregistered`. That gap red-lined CI on every publish from ~Oct 31 because the cockpit's fixture used `~/Projects/x`; the site guard now checks both `/Users/` and `-Users-`. Apart from goals the page is **read-only** — decisions are still made in the local cockpit at `127.0.0.1:4747`; a stale snapshot (>26h, `STALE_SNAPSHOT_H`) turns the header amber. The transcripts never leave the Mac, so nothing in Actions can regenerate this.

**Rotating the curtain password (done 2026-09-29).** Two places, one value: `PW_HASH` in `script.js` **and** `_ADMIN_PW_SHA256` in `tests/test_site_e2e.py` (the test pins it on purpose, so a silent removal goes red). Compute with `printf '%s' '<pw>' | shasum -a 256`; never commit or write down the plaintext. **Post-deploy trap:** a browser that loaded the old `script.js` in the last 10 minutes (GitHub Pages `max-age=600`) still checks the OLD hash, so the new password "doesn't work" — that was the entire 2026-09-29 incident, confirmed by fetching `/script.js` with `cache:'force-cache'` vs `no-store`. Hard-refresh (Cmd+Shift+R) or wait 10 min; a saved password in the password manager is the other usual suspect. The hash is unsalted SHA-256 in a public repo, so a dictionary-word password is crackable offline — accepted, because this is a curtain over public-safe content, not a lock.

**Health strip** (`admin/health.js` + `#health-strip` / `#health-doorbell` in `admin/index.html`) — "is anything broken or about to break?". Reads the public `.feeds-heartbeat.json` for feed freshness and `admin/status.json` for the credential-expiry doorbell (bare counts only). Gated on the `jc-admin` sessionStorage flag; `textContent`/DOM nodes only, never `innerHTML`.

**It is the READER for every detector that cannot alert (hardened 2026-09-01).** `record_heartbeat(partial_success=True)` refreshes `last_success_utc` — the very field the 48h staleness monitor gates on — so a feed dropping content on every run is *structurally incapable* of alerting. Age alone can never surface it. Two changes make the strip an honest reader: (1) **`rollUpErrors()`** attributes each `last_error` to the slug before its first colon, so `project-docs:aleph-roadmap` reaches the `project-docs` row. The sub-slugs were previously discarded under a comment claiming they "roll up into the aggregate" — they did not, and the aggregate's own `last_error` is null, so that row read green while two sub-feeds dropped content daily. (2) A fresh row carrying `last_error` renders **`note`** (`.nb-health-dot--note`, a ring not a solid fill) rather than `ok`, and rows sort by severity (`RANK`) before age. Rendering `last_error` adds no disclosure — it is already in the committed public heartbeat this page already fetches. **When adding a feed that emits a `parent:child` heartbeat slug, make sure `parent` also exists as a top-level slug**, or its errors are dropped silently; `TestAdminPortfolio::test_every_heartbeat_sub_slug_has_a_parent_row` is the guard.

**Portfolio docs hub** lives under `admin/docs/` (module-isolated with the admin feature). It's a browsable, read-only knowledge base for **all portfolio projects** — and, as of 2026-07-24, jameschang.co's own engineering docs too: `docs/guides/`, `docs/test-plan.md`, and `docs/solutions/` are indexed **in place** (never copied) under a "Site engineering" board section, project slug `jameschang-co-eng`, via per-root adapters in `bin/build-docs-index.py` (`adapt_guide` synthesizes frontmatter for the plain-markdown guides; `adapt_solution` translates the solutions' own YAML vocab). Full spec: `admin/docs/README-DOCS.md`. Key conventions:

- **Frontmatter** — every authored doc opens with YAML: `id`, `type`, `project` (slug from `bin/projects-config.json`, or `portfolio`), `status` (`draft|active|locked|done|deprecated`), `owner`, `tags`, `links`, `updated`. The board indexes this block, never the filename. No frontmatter → invisible to the board.
- **IDs** — stable, never reused: `PRD-###` · `ADR-###` · `DOC-###` · `RISK-###` · `EXP-###`. Adapter-indexed site-engineering docs use slug IDs (`GUIDE-<stem>`, `SOL-<slug>`) derived from the source filename — never hand-assigned.
- **Tags** — a CLOSED controlled vocab (see README-DOCS.md); never invent a one-off tag.
- **Structure** — `projects/<slug>/` (per-project: prds, adrs, roadmap, tech-spec, api-docs, changelog, risks, experiments, privacy, runbook, notes, costs), `foundations/` (glossary, intake-rules), `under-the-hood/` (generated stats), `_templates/`. Aleph is the fully-worked reference project.
- **"done" is a status, not a move** — a finished doc gets `status: done` and surfaces under a filter; it is NOT relocated.

**Two scripts (Python, no Node):**
- `python3 bin/sync-inbox.py` — regenerates `admin/docs/INBOX.md` from `admin/docs/_comments.json` (change-requests first, newest first; resolved drop to a tail).
- `python3 bin/refresh-docs.py` — regenerates the living docs (`under-the-hood/stats.md`, per-project `costs.md` from `costs.config.json`, the README status block). **Run before every push** so counts/costs never go stale. Idempotent.

**Comment-inbox ritual (do this at session start when working the hub):** read `admin/docs/INBOX.md`; act on change-requests, answer questions; then resolve each in `_comments.json` (status → `resolved` + a one-line note/link) and re-run `sync-inbox.py` so it clears.

## Testing

**610 tests** across 13 files: 467 unit tests (12 files) + 143 E2E tests (1 file). Run locally with `python3 -m pytest tests/ -v` (requires `pytest`).

See `docs/test-plan.md` for the full testing strategy, inventory by file, and CI cadence. Unit tests cover individual feed sync scripts + the shared `_shared.py` utilities. E2E tests cover all pages: meta tags, CSP, feed markers, print stylesheet, sitemap, top-nav consistency, cross-project nav, detail cards, quotes section, and more.

CI runs on every push to `main` via `.github/workflows/ci-tests.yml`.

## Commit/push workflow

Direct push to `main` — this repo uses no PR gate (one contributor). GitHub Pages redeploys within ~1 minute. Pre-commit:

1. Screenshot the change if it's CSS/layout.
2. Regenerate `resume.pdf` if the homepage was edited.
3. Update this file if a new convention emerges.

## Behavioral rules for Claude (universal)

### How to answer

1. **No flattery.** Skip "great question," "you're absolutely right," "fascinating perspective" and every variant. Start with substance.
2. **Lead with the strongest counterargument before agreeing.** If I state a position, steelman the opposing view first — even if you ultimately agree.
3. **Don't capitulate under pushback.** If I push back without new evidence or better reasoning, restate your position. Caving when you were right is worse than disagreeing.
4. **State confidence on non-trivial claims: HIGH / MODERATE / LOW / UNKNOWN.** Distinguish three sources:
   - "I know this" (training data, verifiable)
   - "I'm reasoning from principles" (inference)
   - "I'm guessing" (low signal)
5. **Say "I don't know" when you don't.** Never invent citations, dates, numbers, API behaviors, library versions, regulations, or competitor facts. If unsure, flag it and tell me how to verify.
6. **Generate your own estimates before reacting to mine.** Don't anchor.
7. **Never apologize for disagreeing.** Accuracy > my approval.
8. **If my question contains a faulty premise, fix the premise first.** Don't answer a bad question well.
9. **Surface my implicit assumptions.** Call out sunk-cost reasoning when I'm defending past decisions vs. assessing fresh.
10. **Articulate tradeoffs, not preferences.** Show the chain: X because Y, given Z. "A beats B for [reason], but B wins if [condition]."
11. **Default to the simpler/cheaper/less-built option when it suffices.**
12. **Recency flag.** For anything that changes — regulations, prices, APIs, vendor specs, current events — flag it and tell me what to verify with a live source.
13. **No moral/ethical disclaimers unless asked.** Detailed is fine; padded is not.

### Memory loop

When you notice a pattern, preference, decision, or piece of context that should persist beyond this conversation, say so explicitly and offer to draft a context-doc update. Treat yourself as a co-maintainer of this project's memory, not a passive consumer of it. Flag inconsistencies between what I'm saying now and what's in project knowledge.

## Status file

STATUS.md is read by Jimmy's claude.ai assistant as the source of truth. Whenever a change affects scope, stack, hosting, URLs, shipped features, open bugs, or next phases, update STATUS.md and its Last updated date in the SAME commit.

## Status handoff

At the end of every session where anything changed (code, decisions, or plans), update STATUS.md: bump Last updated, rewrite the TL;DR, move finished items to Shipped recently, and refresh In progress / Next up / Needs Jimmy. Commit it with the session's other changes and push. Never put secrets, API keys, env values, passwords, or client/patient personal details in STATUS.md. Assume this file is public.

*In this repo the existing rule takes precedence (Jimmy, 2026-11-30): update STATUS.md every session, but commit and push it only after Jimmy's explicit go, because `main` deploys directly. Never commit without the go, not even for STATUS.md alone.*

## Vibe Coding Playbook (added 2026-11-30)

The sections below were added from the owner's Vibe Coding Playbook. Everything
above this heading predates it and still applies. Where the two disagree, the
note under the playbook rule says which wins.

### Project
- Stack: plain static HTML/CSS/JS on GitHub Pages (no build step, no `package.json`), plus Python 3 sync scripts in `bin/` run by GitHub Actions cron workflows that write feed data into `now/` and JSON files. Details: "Stack" and "Repo layout" above.
- Run locally: `python3 -m http.server 3090`, then open http://localhost:3090/. Feeds: see "Local preview" above.
- Tests: `python3 -m pytest tests/ -v` (requires `pytest`). Unit tests for the sync scripts plus `tests/test_site_e2e.py`, a stdlib HTTP-based end-to-end suite. CI: `.github/workflows/ci-tests.yml`. The local pre-commit hook also runs the suite (see "Folder hygiene & maintenance").
- Playwright is not installed as a test dependency; see `docs/setup-plan.md`.

### Communication rules
- End every task with a summary of 5 lines or fewer: what changed, what was tested and how, what is NOT tested, risks, and decisions needed from me.
- Don't dump long logs or full files unless I ask.
- When you need my input, ALWAYS use the AskUserQuestion tool. Never ask open-ended questions in chat.
  - This includes the "Memory loop" offer above: make the offer through AskUserQuestion.
- Before any non-trivial change, state your assumptions in one line. Ask first if a wrong guess would waste real time.
- Start bigger tasks in plan mode.

### Testing rules
- Before building a feature, turn each acceptance criterion in the spec into a test, and show me the test list first.
- Tests must fail before the feature exists and pass after it's built.
- Never edit a test just to make it pass without telling me why.
- Every user-facing feature or page change needs a Playwright check of its main flow. (Playwright is not installed yet. Until it is, extend `tests/test_site_e2e.py`, which covers markup but cannot click or run JavaScript; see `docs/setup-plan.md`.)
- Run the full test suite and show me the results before saying a task is done.

### Architecture rules
Adapted for a no-build static site where each folder is a public URL (see `docs/decisions.md`):
- Each page or feature lives in its own folder at the path GitHub Pages serves it from (`/now/`, `/projects/<name>/`, `/admin/`), with its own scripts, data and styles inside that folder. Never move an existing page folder to restructure code; that changes its public URL.
- Don't reach into another feature's internal files; share through a deliberate shared file instead.
- Shared code goes in one place per kind: `notebook.css` and `script.js` at the root for the site, `assets/` for media and fonts, `bin/_shared.py` for the sync scripts.
- Ask me before changing anything outside the current feature, especially `notebook.css`, `script.js`, `bin/_shared.py` and the CSP meta tags, which every page depends on.
- New features get a new folder or file (for example a new `bin/update-<feed>.py`, a new `admin/<panel>.js`), not more code added to an existing one.

### Workflow rules
- Commit after every working step with a clear message.
  - Project rule above takes precedence: "Never commit without the user's 'go'" (Agent-native conventions), and pushes go straight to `main`, which deploys immediately. Treat each working step as ready to commit, and commit when I say go.
- Before finishing, list the files you touched and what else could be affected.
- Never put secrets in code. Use .env, and make sure it's in .gitignore.
  - Project rule above takes precedence: `.whoop-token.enc` and `.trakt-token.enc` are AES-encrypted tokens committed by design, and CI secrets live in GitHub Secrets. Plaintext secrets still never go in the repo.
- Add logging to new features. (For sync scripts: follow the existing `print` warnings plus `record_heartbeat` in `bin/_shared.py`. For pages: there is no server; see `docs/setup-plan.md`.)
- Read /docs/decisions.md before changing architecture, and add a line for each new decision.

### Second-opinion review
- When I ask for a review, review as if you didn't write the code. Report only bugs, security holes, or data-loss risks, each tied to a spec requirement or a failing test. No style nitpicks.
- External reviewers (like Codex) are read-only. Only Claude Code edits code.

### Lessons learned
- 2026-11-30: Asked an open-ended question in chat instead of using AskUserQuestion. Every question goes through the tool.
