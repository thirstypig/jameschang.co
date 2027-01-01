---
status: pending
priority: p3
issue_id: "153"
tags: [code-review, documentation, audit]
dependencies: []
---

## Quarterly Solutions Audit — 2027-01-01

Audited all docs under `docs/solutions/` against current repo state (file paths, test class/function names, counts, cross-references). Suite: 612 passed, 1 skipped; 413 tracked files; 13 projects in `bin/projects-config.json`.

### Summary

- **Total docs scanned:** 27 (was 21 at the 2026-10-01 audit; 6 added since)
- **VERIFIED:** 22
- **DRIFTED:** 3
- **UNVERIFIABLE:** 2 (external systems: macOS `sips` behavior, Plex relay). Spotify vendor policy is covered by the drift item below.

### DRIFTED docs

- **`logic-errors/activity-recency-misreads-maintenance-mode-as-active-work.md`** (lines 42, 302): links `todos/148-pending-p3-chore-commits-promote-projects-to-active.md`. The file is now `todos/148-complete-p3-chore-commits-promote-projects-to-active.md`, so the link is dead. Line 302 also still calls the item "still-deferred".
- **`security-issues/secret-leak-guard-for-generated-committed-public-artifact.md`** (line 220): references `docs/superpowers/specs/2026-07-24-site-engineering-docs-in-hub-design.md`, which does not exist. `docs/superpowers/specs/` has no such file.
- **`feed-heartbeat-on-noop-path-hides-upstream-api-failure.md`, `spotify-development-mode-lockdown-strands-personal-app-feed.md`, `relative-time-html-defeats-content-changed-cache.md`** (all under `integration-issues/`): cite `spotify-sync.yml` / `.github/workflows/spotify-sync.yml` as live. The workflow was renamed to `spotify-sync.yml.disabled` on 2026-10-24. The references are historical narrative, so a short note is enough.

### Checked, not drift

- The `../` cross-reference links between solution docs resolve when read relative to each file.
- `TestBrandingRegression` in `static-site-branding-sweep-four-pitfalls.md` is an illustrative template, not a claim about an existing test.
- `styles.css` and `work/work.css` in `ui-bugs/css-dark-mode-dual-selector-consistency.md` are already flagged there as retired and historical.
- The 157/525 test counts in `hand-listed-ci-test-files-silently-exclude-new-tests.md` are point-in-time. The 87 tests in `tests/test_project_docs.py` and the 13-project count both match.

### Recommendation

Fix the dead `todos/148` link and the missing spec reference, and add a "disabled 2026-10-24" note to the Spotify workflow references. The remaining docs need no change.
