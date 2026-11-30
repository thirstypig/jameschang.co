# Architecture decisions

One line per decision, newest at the bottom. Read this before changing the
architecture, and add a line for each new decision. Each entry below was
recorded from `CLAUDE.md` on 2026-11-30; follow the pointer there for detail.

- Plain static HTML/CSS/JS with no build step, no framework and no `package.json`, on GitHub Pages; Python 3 is the only tooling dependency. (CLAUDE.md "Stack")
- /now data comes from Python cron scripts in `bin/` run by GitHub Actions, which commit the data and a per-feed `.feeds-heartbeat.json`; a staleness monitor opens a GitHub issue when a feed goes quiet. (CLAUDE.md "Data feeds on /now")
- Long-lived OAuth refresh tokens are committed AES-encrypted (`.whoop-token.enc`, `.trakt-token.enc`) and decrypted at runtime with a key held in GitHub Secrets. (CLAUDE.md "Repo layout")
- 2026-04-27: One design system site-wide (`notebook.css`); `/projects/*` adds `projects/projects.css` for page-specific components only. (CLAUDE.md "Repo layout")
- `/admin/` is a curtain, not a lock: a hashed password in a public repo over public-safe content only. (CLAUDE.md "Admin area + portfolio docs hub")
- The admin docs hub indexes site-engineering docs in place, never copying them, through per-root adapters in `bin/build-docs-index.py`. (CLAUDE.md "Admin area + portfolio docs hub")
- 2026-09-30: `admin/goals.json` is the single source of truth for goals, and the cockpit snapshot is published as-is with two enforced carve-outs (session titles, local paths). (CLAUDE.md "Admin area + portfolio docs hub")
- The bucket-list admin on thirstypig.com shares one fine-grained PAT across two repos, a deliberate UX trade-off. (CLAUDE.md "Cross-repo PAT trade-off")
- Direct push to `main`, no PR gate (one contributor). (CLAUDE.md "Commit/push workflow")
- 2026-11-30: Adopted the Vibe Coding Playbook. Its "/features/<name> folders and a /shared folder" rule was adapted to this static site: each page folder is a public URL and already acts as the feature folder, and shared code stays in `notebook.css`, `script.js`, `assets/` and `bin/_shared.py`. A literal `/features` tree would change public URLs.
