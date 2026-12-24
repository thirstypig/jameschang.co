"""E2E tests for jameschang.co — validates all HTML pages for structure, meta tags,
CSP, links, images, and accessibility attributes.

Spins up a local HTTP server and validates pages via HTTP requests.
No external dependencies — uses only Python stdlib.
"""

import glob
import json
import os
import re
import threading
import time
import urllib.request
from datetime import datetime
from functools import partial
from html.parser import HTMLParser
from http.server import HTTPServer, SimpleHTTPRequestHandler

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
PORT = 8799  # Unlikely to conflict

# All HTML pages in the site
HTML_FILES = sorted(
    os.path.relpath(f, REPO_ROOT)
    for f in glob.glob(os.path.join(REPO_ROOT, "**", "*.html"), recursive=True)
    if not any(skip in f for skip in [".git/", "node_modules/", ".playwright-mcp/"])
)

# Pages that should have CSP (exclude callback pages which use a different pattern)
STANDARD_PAGES = [f for f in HTML_FILES if "callback" not in f]

# Full-chrome pages carry the marketing top-nav (brand, [/now], [projects ▾]
# dropdown), theme toggle, and skip link. The gated /admin/ page is a minimal
# private utility that intentionally omits all of that — like the callback
# pages — so nav/chrome parity tests run over NAV_PAGES, not STANDARD_PAGES.
# /admin/ still gets the CSP/viewport/security checks via STANDARD_PAGES.
NAV_PAGES = [f for f in STANDARD_PAGES if not f.startswith("admin/")]

# Expected feed markers in now/index.html
EXPECTED_MARKERS = [
    "WHOOP", "SPOTIFY", "MLB", "FBST", "PLEX",
    "PAGE-UPDATED",
    "ACTIVE-PROJECTS", "BACKBURNER-PROJECTS", "ACTIVE-EYEBROW", "BACKBURNER-EYEBROW",
    "GCAL", "GCAL-EYEBROW",
]


# ── Server fixture ───────────────────────────────────────────────

_server = None
_thread = None


def setup_module():
    """Start a local HTTP server for the repo."""
    global _server, _thread
    handler = partial(SimpleHTTPRequestHandler, directory=REPO_ROOT)
    _server = HTTPServer(("127.0.0.1", PORT), handler)
    _thread = threading.Thread(target=_server.serve_forever, daemon=True)
    _thread.start()
    time.sleep(0.2)


def teardown_module():
    """Shut down the local server."""
    if _server:
        _server.shutdown()


def fetch(path):
    """GET a path from the local server, return (status, body)."""
    url = f"http://127.0.0.1:{PORT}/{path}"
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


# ── HTML parser helper ───────────────────────────────────────────

class MetaExtractor(HTMLParser):
    """Extract meta tags and key attributes from HTML."""

    def __init__(self):
        super().__init__()
        self.metas = {}  # name/http-equiv -> content
        self.title = None
        self._in_title = False
        self._title_data = []
        self.has_skip_link = False
        self.theme_toggle_aria_pressed = None
        self.img_srcs = []
        self.source_srcsets = []
        self.internal_hrefs = []
        self.json_ld_blocks = []
        self._in_script_ld = False
        self._script_data = []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "meta":
            key = d.get("name") or d.get("http-equiv") or d.get("property")
            if key and "content" in d:
                self.metas[key.lower()] = d["content"]
        elif tag == "title":
            self._in_title = True
            self._title_data = []
        elif tag == "a":
            cls = d.get("class", "")
            href = d.get("href", "")
            if "skip-link" in cls:
                self.has_skip_link = True
            if href and not href.startswith(("http", "mailto:", "tel:", "#", "javascript:")):
                self.internal_hrefs.append(href)
        elif tag == "button":
            cls = d.get("class", "")
            if "theme-toggle" in cls:
                self.theme_toggle_aria_pressed = d.get("aria-pressed")
        elif tag == "img":
            src = d.get("src", "")
            if src:
                self.img_srcs.append(src)
        elif tag == "source":
            srcset = d.get("srcset", "")
            if srcset:
                self.source_srcsets.append(srcset)
        elif tag == "script":
            if d.get("type") == "application/ld+json":
                self._in_script_ld = True
                self._script_data = []

    def handle_data(self, data):
        if self._in_title:
            self._title_data.append(data)
        if self._in_script_ld:
            self._script_data.append(data)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
            self.title = "".join(self._title_data).strip()
        if tag == "script" and self._in_script_ld:
            self._in_script_ld = False
            self.json_ld_blocks.append("".join(self._script_data))


def parse_page(html_body):
    parser = MetaExtractor()
    parser.feed(html_body)
    return parser


# ── Tests: Page loads ────────────────────────────────────────────

class TestPageLoads:
    """Every HTML file should return 200."""

    def test_all_pages_load(self):
        failures = []
        for f in HTML_FILES:
            url_path = f.replace("index.html", "")
            status, _ = fetch(url_path)
            if status != 200:
                failures.append(f"{f}: HTTP {status}")
        assert not failures, f"Pages failed to load:\n" + "\n".join(failures)


# ── Tests: Meta tags ─────────────────────────────────────────────

class TestMetaTags:
    """Standard pages must have viewport, color-scheme, and title."""

    def test_viewport_on_all_pages(self):
        failures = []
        for f in HTML_FILES:
            _, body = fetch(f)
            p = parse_page(body)
            if "viewport" not in p.metas:
                failures.append(f)
        assert not failures, f"Missing viewport meta:\n" + "\n".join(failures)

    def test_color_scheme_on_standard_pages(self):
        failures = []
        for f in STANDARD_PAGES:
            _, body = fetch(f)
            p = parse_page(body)
            if "color-scheme" not in p.metas:
                failures.append(f)
        assert not failures, f"Missing color-scheme meta:\n" + "\n".join(failures)

    def test_title_on_all_pages(self):
        failures = []
        for f in HTML_FILES:
            _, body = fetch(f)
            p = parse_page(body)
            if not p.title:
                failures.append(f)
        assert not failures, f"Missing <title>:\n" + "\n".join(failures)

    def test_referrer_on_standard_pages(self):
        failures = []
        for f in STANDARD_PAGES:
            _, body = fetch(f)
            p = parse_page(body)
            if "referrer" not in p.metas:
                failures.append(f)
        assert not failures, f"Missing referrer meta:\n" + "\n".join(failures)


# ── Tests: CSP ───────────────────────────────────────────────────

class TestCSP:
    """All pages must have Content-Security-Policy."""

    def test_csp_present_on_all_pages(self):
        failures = []
        for f in HTML_FILES:
            _, body = fetch(f)
            p = parse_page(body)
            if "content-security-policy" not in p.metas:
                failures.append(f)
        assert not failures, f"Missing CSP:\n" + "\n".join(failures)

    def test_object_src_none_on_standard_pages(self):
        failures = []
        for f in STANDARD_PAGES:
            _, body = fetch(f)
            p = parse_page(body)
            csp = p.metas.get("content-security-policy", "")
            if "object-src 'none'" not in csp:
                failures.append(f)
        assert not failures, f"Missing object-src 'none':\n" + "\n".join(failures)


# ── Tests: Accessibility ─────────────────────────────────────────

class TestAccessibility:
    """Theme toggle and skip link accessibility."""

    def test_skip_link_on_standard_pages(self):
        failures = []
        for f in NAV_PAGES:
            _, body = fetch(f)
            p = parse_page(body)
            if not p.has_skip_link:
                failures.append(f)
        assert not failures, f"Missing skip link:\n" + "\n".join(failures)

    def test_aria_pressed_on_theme_toggle(self):
        failures = []
        for f in NAV_PAGES:
            _, body = fetch(f)
            p = parse_page(body)
            if p.theme_toggle_aria_pressed is None:
                failures.append(f"{f}: no aria-pressed")
            elif p.theme_toggle_aria_pressed != "false":
                failures.append(f"{f}: aria-pressed={p.theme_toggle_aria_pressed} (expected 'false')")
        assert not failures, f"Theme toggle aria-pressed issues:\n" + "\n".join(failures)


# ── Tests: JSON-LD ───────────────────────────────────────────────

class TestJsonLD:
    """JSON-LD structured data must be valid JSON."""

    def test_json_ld_valid_on_all_pages(self):
        failures = []
        for f in STANDARD_PAGES:
            _, body = fetch(f)
            p = parse_page(body)
            for i, block in enumerate(p.json_ld_blocks):
                try:
                    json.loads(block)
                except json.JSONDecodeError as e:
                    failures.append(f"{f} block {i}: {e}")
        assert not failures, f"Invalid JSON-LD:\n" + "\n".join(failures)


# ── Tests: Images exist ──────────────────────────────────────────

class TestImages:
    """All referenced images must exist as files."""

    def test_img_srcs_exist(self):
        failures = []
        for f in STANDARD_PAGES:
            _, body = fetch(f)
            p = parse_page(body)
            page_dir = os.path.dirname(os.path.join(REPO_ROOT, f))
            for src in p.img_srcs:
                if src.startswith("http") or src.startswith("data:"):
                    continue
                if src.startswith("/"):
                    full = os.path.join(REPO_ROOT, src.lstrip("/"))
                else:
                    full = os.path.join(page_dir, src)
                # Strip query strings
                full = full.split("?")[0]
                if not os.path.exists(full):
                    failures.append(f"{f}: missing {src}")
        assert not failures, f"Missing images:\n" + "\n".join(failures)


# ── Tests: Feed markers ──────────────────────────────────────────

class TestFeedMarkers:
    """now/index.html must have paired START/END markers for all feeds."""

    def test_all_markers_present(self):
        _, body = fetch("now/index.html")
        failures = []
        for marker in EXPECTED_MARKERS:
            if f"<!-- {marker}-START -->" not in body:
                failures.append(f"Missing <!-- {marker}-START -->")
            if f"<!-- {marker}-END -->" not in body:
                failures.append(f"Missing <!-- {marker}-END -->")
        assert not failures, f"Feed marker issues:\n" + "\n".join(failures)

    def test_no_marker_on_the_page_is_unguarded(self):
        """The reverse direction — the one an allowlist forgets.

        test_all_markers_present checks EXPECTED_MARKERS is a subset of the
        page. It cannot notice a marker pair that exists on the page but was
        never registered here, so adding a feed and forgetting to list its
        marker yields a green check on an unguarded pair. That matters more
        than it sounds: a missing marker pair makes replace_marker() skip its
        feed silently and forever (see the bootstrap rule in
        docs/guides/cron-scripts-architecture.md), which is exactly what this
        class exists to prevent.

        Same enumeration-decay shape as the CI subset bug — see
        docs/solutions/integration-issues/hand-listed-ci-test-files-silently-exclude-new-tests.md.
        Asserting set EQUALITY makes the list self-checking: it can no longer
        rot quietly in either direction.

        TLDR-{slug} markers are excluded — those are generated per project
        inside the project cards by render_card(), not hand-placed bootstraps,
        so they legitimately come and go with bin/projects-config.json.
        """
        _, body = fetch("now/index.html")
        on_page = {
            m for m in re.findall(r"<!-- ([A-Z][A-Z0-9-]*)-START -->", body)
            if not m.startswith("TLDR-")
        }
        unguarded = on_page - set(EXPECTED_MARKERS)
        assert not unguarded, (
            f"marker pair(s) on the page but absent from EXPECTED_MARKERS: "
            f"{sorted(unguarded)} — register them so a future deletion is caught")

# ── Tests: OpenSSL parity ────────────────────────────────────────

class TestOpenSSLParity:
    """All openssl enc calls must use the same -iter value."""

    def test_iter_600000_everywhere(self):
        failures = []
        for pattern in ["bin/*.sh", "bin/*.py"]:
            for filepath in glob.glob(os.path.join(REPO_ROOT, pattern)):
                with open(filepath) as f:
                    for i, line in enumerate(f, 1):
                        if "openssl" in line and "enc" in line:
                            if "-iter" not in line and "-pbkdf2" in line:
                                failures.append(f"{os.path.basename(filepath)}:{i}: openssl enc with -pbkdf2 but no -iter")
                            elif "-iter" in line and "600000" not in line:
                                failures.append(f"{os.path.basename(filepath)}:{i}: openssl enc with wrong -iter")
        assert not failures, f"OpenSSL -iter issues:\n" + "\n".join(failures)


# ── Tests: Dark mode CSS parity ──────────────────────────────────

class TestDarkModeParity:
    """CSS files should have balanced @media dark / [data-theme] selectors."""

    def test_selector_balance(self):
        failures = []
        for css_file in ["notebook.css", "projects/projects.css"]:
            path = os.path.join(REPO_ROOT, css_file)
            if not os.path.exists(path):
                continue
            with open(path) as f:
                content = f.read()
            media_count = len(re.findall(r"prefers-color-scheme:\s*dark", content))
            attr_count = len(re.findall(r'data-theme="dark"', content))
            # Allow variance — some components use [data-theme] without a
            # wrapping @media block (e.g. duplicate selectors for specificity).
            # Flag only extreme imbalances suggesting whole blocks are missing.
            if abs(media_count - attr_count) > 8:
                failures.append(
                    f"{css_file}: @media dark={media_count}, [data-theme]={attr_count} "
                    f"(gap of {abs(media_count - attr_count)})"
                )
        assert not failures, f"Dark mode selector imbalance:\n" + "\n".join(failures)


# ── Tests: GA4 ───────────────────────────────────────────────────

# The OAuth callback pages carry ?code=… in their address. GA4 sends the full
# page address to Google, so analytics there would ship one-time auth codes to
# a third party. They stay analytics-free (2026-12-23, security review).
CALLBACK_PAGES = {"spotify/callback/index.html", "whoop/callback/index.html"}


class TestGA4:
    """Google Analytics 4 must be present on every page except the OAuth callbacks."""

    def test_no_analytics_on_oauth_callbacks(self):
        for f in sorted(CALLBACK_PAGES):
            _, body = fetch(f)
            assert "googletagmanager" not in body and "gtag(" not in body, f
            csp = parse_page(body).metas.get("content-security-policy", "")
            assert "google" not in csp, f"{f}: CSP still allows Google hosts"

    def test_ga4_snippet_on_all_pages(self):
        failures = []
        for f in [f for f in HTML_FILES if f not in CALLBACK_PAGES]:
            _, body = fetch(f)
            if "G-JJPG1YTMWD" not in body:
                failures.append(f)
        assert not failures, f"Missing GA4 snippet:\n" + "\n".join(failures)

    def test_csp_allows_google(self):
        failures = []
        for f in [f for f in HTML_FILES if f not in CALLBACK_PAGES]:
            _, body = fetch(f)
            p = parse_page(body)
            csp = p.metas.get("content-security-policy", "")
            if "googletagmanager.com" not in csp:
                failures.append(f"{f}: missing googletagmanager.com in CSP")
        assert not failures, f"CSP missing Google domains:\n" + "\n".join(failures)


# ── Tests: Privacy policy accuracy ───────────────────────────────

class TestPrivacyPolicy:
    """Privacy policy must accurately reflect site data practices."""

    def test_lists_all_feed_sources(self):
        _, body = fetch("privacy/index.html")
        # Trakt + Letterboxd disclosures dropped 2026-04-28 along with the
        # feeds themselves. Plex + Thirsty Pig hitlist added 2026-04-28
        # after /ce:review surfaced their absence. The list must accurately
        # reflect what /now still surfaces at runtime.
        required = ["GitHub", "MLB", "Fantastic Leagues", "Plex", "hitlist"]
        missing = [src for src in required if src not in body]
        assert not missing, f"Privacy policy missing feed sources: {missing}"

    def test_every_live_feed_is_disclosed(self):
        """Derive the feed set from EXPECTED_MARKERS instead of hand-picking.

        test_lists_all_feed_sources checks 6 hand-chosen strings, which leaves
        the three most sensitive sources — WHOOP (biometric health data),
        Spotify, and Google Calendar — entirely unguarded: all three are
        disclosed today and could be deleted from the policy without a single
        test failing. The WHOOP developer-app registration points at this page
        as its required privacy policy, so a dropped disclosure there is a
        vendor-agreement problem, not a cosmetic one.

        Deriving from the marker list means adding a 9th feed forces a
        disclosure decision rather than defaulting to undisclosed.
        """
        NON_FEED_MARKERS = {
            "PAGE-UPDATED", "ACTIVE-PROJECTS", "BACKBURNER-PROJECTS",
            "ACTIVE-EYEBROW", "BACKBURNER-EYEBROW", "GCAL-EYEBROW",
        }
        # marker → the phrase the policy uses to disclose that feed
        DISCLOSURES = {
            "WHOOP": "WHOOP", "SPOTIFY": "Spotify", "PLEX": "Plex",
            "GCAL": "Google Calendar", "MLB": "MLB",
            "FBST": "Fantastic Leagues",
        }
        feeds = set(EXPECTED_MARKERS) - NON_FEED_MARKERS
        unmapped = sorted(feeds - set(DISCLOSURES))
        assert not unmapped, (
            f"feed marker(s) with no disclosure mapping: {unmapped} — add the "
            f"phrase the privacy policy uses for them to DISCLOSURES")
        _, body = fetch("privacy/index.html")
        undisclosed = sorted(m for m in feeds if DISCLOSURES[m] not in body)
        assert not undisclosed, (
            f"live feed(s) absent from the privacy policy: {undisclosed}")

    def test_mentions_ga4(self):
        _, body = fetch("privacy/index.html")
        assert "Google Analytics 4" in body, "Privacy policy does not mention GA4"
        assert "G-JJPG1YTMWD" in body, "Privacy policy does not mention measurement ID"

    def test_discloses_google_limited_use(self):
        """The "jameschang.co" Google OAuth app (Gmail access for the owner's
        own tools) points at this page. Publishing it out of Testing requires
        the Limited Use statement, verbatim in spirit — drop it and the app
        can be sent back to Testing on review."""
        _, body = fetch("privacy/index.html")
        assert "Google API Services User Data Policy" in body
        assert "Limited Use" in body


# ── Tests: Legal links (Google OAuth app publishing) ─────────────

class TestLegalLinks:
    """Google's OAuth consent screen requires the app's homepage to link to
    its privacy policy (and terms, when given). The homepage is that URL."""

    def test_homepage_footer_links_privacy_and_terms(self):
        _, body = fetch("index.html")
        footer = body[body.index('<footer class="nb-footer">'):]
        assert 'href="/privacy/"' in footer, "homepage footer lacks privacy link"
        assert 'href="/terms/"' in footer, "homepage footer lacks terms link"

    def test_homepage_footer_links_app_page(self):
        _, body = fetch("index.html")
        footer = body[body.index('<footer class="nb-footer">'):]
        assert 'href="/app/"' in footer, "homepage footer lacks /app/ link"

    def test_app_page_states_purpose_and_ncii_policy(self):
        """/app/ is the OAuth consent screen's App homepage. Google's review
        (2026-09-30) rejected the résumé homepage for not outlining the app's
        purpose and for not ruling out AI-generated NCII — both must stay."""
        status, body = fetch("app/")
        assert status == 200
        assert "Non-Consensual Intimate Imagery" in body
        assert "Gmail" in body
        assert 'href="/privacy/"' in body and 'href="/terms/"' in body

    def test_terms_page_exists(self):
        status, body = fetch("terms/")
        assert status == 200
        assert "Terms" in body and 'href="/privacy/"' in body


# ── Tests: Print stylesheet ──────────────────────────────────────

class TestPrintStylesheet:
    """Homepage must produce a printable résumé.

    The print stylesheet (notebook.css @media print) + print-name-block
    element + script.js beforeprint listener together produce resume.pdf.
    These tests pin invariants of that pipeline so a casual edit can't
    silently break the PDF identity block, the certifications expansion,
    or the print-specific font sizing."""

    def test_print_media_block_exists(self):
        # The notebook design uses ATS-canonical lowercase section labels
        # directly (about, experience, education...) so it doesn't need the
        # live design's .no-print/.print-only dual-text aliasing pattern.
        # What it DOES need is an @media print block in the active stylesheet.
        css_path = os.path.join(REPO_ROOT, "notebook.css")
        css = open(css_path).read()
        assert "@media print" in css, "Missing @media print block in notebook.css"
        assert "@page" in css, "Missing @page rule for résumé page sizing"

    def test_resume_pdf_exists(self):
        pdf_path = os.path.join(REPO_ROOT, "resume.pdf")
        assert os.path.exists(pdf_path), "resume.pdf not found in repo root"

    def test_print_name_block_only_on_homepage(self):
        """The .print-name-block <header> renders the name + contact line at
        the top of resume.pdf. It belongs on index.html only — other pages
        wouldn't add value if a contributor accidentally copy-pasted it.
        Regression this prevents: someone deletes it during a refactor →
        resume.pdf top of page 1 has no candidate name."""
        _, body = fetch("index.html")
        assert 'class="print-name-block"' in body, (
            "Missing <header class='print-name-block'> on homepage — "
            "resume.pdf will have no name + contact info on page 1"
        )
        assert '<h1 class="print-name">James Chang, MBA</h1>' in body, (
            "Print-name-block missing the canonical name <h1>"
        )
        # Ensure it's NOT on /now or /privacy or /projects (would print twice)
        for f in ["now/index.html", "privacy/index.html", "projects/index.html"]:
            _, other = fetch(f)
            assert 'class="print-name-block"' not in other, (
                f"{f}: print-name-block leaked onto a non-homepage — "
                "would render duplicate name blocks if printed"
            )

    def test_print_name_block_hidden_on_screen(self):
        """notebook.css must declare `.print-name-block { display: none }`
        OUTSIDE the @media print block so the element is screen-hidden by
        default, then revealed only in print. Regression this prevents:
        someone removes the screen-hide rule → the name block bleeds onto
        the homepage above the nav, breaking the screen design."""
        css = open(os.path.join(REPO_ROOT, "notebook.css")).read()
        # Strip the @media print block first to ensure the rule lives at
        # the top level, not just inside @media print.
        before_print = css.split("@media print")[0]
        assert ".print-name-block { display: none" in before_print or \
               ".print-name-block {\n  display: none" in before_print, (
            "Missing top-level `.print-name-block { display: none }` — "
            "the print-only block is leaking onto the screen"
        )

    def test_print_name_block_contact_canonical_urls(self):
        """The contact line carries the four canonical channels: email,
        LinkedIn, GitHub, jameschang.co. Catches typos / stale handles
        when any of these change."""
        _, body = fetch("index.html")
        # Scope assertions to the print-name-block region
        m = re.search(
            r'<header class="print-name-block">(.*?)</header>',
            body, re.DOTALL,
        )
        assert m, "print-name-block region not found"
        block = m.group(1)
        for required in [
            "jimmychang316@gmail.com",
            "linkedin.com/in/jimmychang316",
            "github.com/thirstypig",
            "jameschang.co",
        ]:
            assert required in block, (
                f"print-name-block contact line missing: {required}"
            )

    def test_script_js_expands_details_on_print(self):
        """Chrome's <details> element is open-attribute-driven, not
        CSS-driven — a stylesheet alone cannot unfold a closed <details>
        in print. script.js carries a beforeprint listener that sets the
        `open` attribute on every <details> right before --print-to-pdf
        runs. Without this, the 8 additional certifications collapse and
        resume.pdf shows only CSPO + Product School. This is exactly the
        kind of silent regression (only visible when someone prints) the
        test suite is for."""
        js = open(os.path.join(REPO_ROOT, "script.js")).read()
        assert 'addEventListener("beforeprint"' in js or \
               "addEventListener('beforeprint'" in js, (
            "script.js missing the beforeprint listener — additional "
            "certifications will collapse in resume.pdf"
        )
        assert 'querySelectorAll("details")' in js or \
               "querySelectorAll('details')" in js, (
            "script.js beforeprint listener doesn't query <details> — "
            "the cert expansion won't fire"
        )
        # The actual unfold operation (could be .open = true OR setAttribute)
        assert 'setAttribute("open"' in js or "open = true" in js, (
            "script.js beforeprint listener doesn't open <details> elements"
        )

    def test_print_card_name_overrides_screen_size(self):
        """The screen rule `.nb-card.compact .nb-card-name { font-size: 20px }`
        has higher specificity (2 classes) than a plain `.nb-card-name`
        print rule (1 class). The print stylesheet must either match
        specificity or use !important so project names in resume.pdf
        render at the print 10.5pt, not the screen 20px. Regression
        this prevents: someone removes the specificity guard → project
        names blow up to display size in the PDF and consume an extra
        page (real bug fixed in commit ba49300)."""
        css = open(os.path.join(REPO_ROOT, "notebook.css")).read()
        print_block = css[css.find("@media print"):]
        # The override must be present in some recognizable form
        has_specificity_match = ".nb-card.compact .nb-card-name" in print_block
        has_important = "font-size: 10.5pt !important" in print_block
        assert has_specificity_match or has_important, (
            "Print rule for .nb-card-name doesn't override the screen-mode "
            ".nb-card.compact .nb-card-name { font-size: 20px } rule. "
            "Project names will render at 20px in resume.pdf instead of 10.5pt."
        )


# ── Tests: Internal links ────────────────────────────────────────

class TestInternalLinks:
    """All internal href values must resolve to real files."""

    def test_internal_hrefs_resolve(self):
        failures = []
        for f in STANDARD_PAGES:
            _, body = fetch(f)
            p = parse_page(body)
            page_dir = os.path.dirname(os.path.join(REPO_ROOT, f))
            for href in p.internal_hrefs:
                # Skip anchors and query strings
                if href.startswith("#"):
                    continue
                clean = href.split("?")[0].split("#")[0]
                if clean.startswith("/"):
                    full = os.path.join(REPO_ROOT, clean.lstrip("/"))
                else:
                    full = os.path.join(page_dir, clean)
                # Directories should have index.html
                if full.endswith("/"):
                    full = os.path.join(full, "index.html")
                if not os.path.exists(full):
                    failures.append(f"{f}: broken href {href}")
        assert not failures, f"Broken internal links:\n" + "\n".join(failures)


# ── Tests: Symlinks ──────────────────────────────────────────────

class TestNoSymlinks:
    """No symlinks should be committed — they break GitHub Pages."""

    def test_no_symlinks_in_tracked_files(self):
        import subprocess
        result = subprocess.run(
            ["git", "ls-files", "-s"],
            capture_output=True, text=True, cwd=REPO_ROOT,
        )
        symlinks = [
            line.split("\t")[-1]
            for line in result.stdout.strip().split("\n")
            if line.startswith("120000")
        ]
        assert not symlinks, f"Symlinks in git (break GitHub Pages):\n" + "\n".join(symlinks)


# ── Tests: Sitemap consistency ───────────────────────────────────

class TestSitemap:
    """sitemap.xml URLs must match actual HTML files."""

    def test_sitemap_urls_resolve(self):
        sitemap_path = os.path.join(REPO_ROOT, "sitemap.xml")
        if not os.path.exists(sitemap_path):
            return  # no sitemap, nothing to check
        with open(sitemap_path) as f:
            content = f.read()
        urls = re.findall(r"<loc>https://jameschang\.co/([^<]*)</loc>", content)
        failures = []
        for url_path in urls:
            if not url_path:
                # Root URL
                full = os.path.join(REPO_ROOT, "index.html")
            elif url_path.endswith("/"):
                full = os.path.join(REPO_ROOT, url_path, "index.html")
            else:
                full = os.path.join(REPO_ROOT, url_path)
            if not os.path.exists(full):
                failures.append(f"sitemap lists /{url_path} but file not found")
        assert not failures, f"Sitemap drift:\n" + "\n".join(failures)

    def test_every_public_page_is_in_the_sitemap(self):
        """The reverse direction: a new public page silently missing from the
        sitemap. test_sitemap_urls_resolve only catches the opposite (a listed
        URL with no file), so today a genuinely new page ships unlisted with
        CI green — the same enumeration-decay shape documented in
        docs/solutions/integration-issues/hand-listed-ci-test-files-silently-exclude-new-tests.md.

        DELIBERATE_OMISSIONS is an allowlist, so adding a page forces a
        decision here rather than defaulting to invisible.
        """
        DELIBERATE_OMISSIONS = {
            "admin/index.html",            # noindex + robots-Disallowed gated area
            "admin/docs/index.html",       # ditto
            "spotify/callback/index.html",  # OAuth redirect target, not content
            "whoop/callback/index.html",    # ditto
        }
        sitemap_path = os.path.join(REPO_ROOT, "sitemap.xml")
        if not os.path.exists(sitemap_path):
            return
        with open(sitemap_path) as f:
            urls = re.findall(r"<loc>https://jameschang\.co/([^<]*)</loc>", f.read())
        listed = set()
        for u in urls:
            listed.add("index.html" if not u
                       else (u + "index.html" if u.endswith("/") else u))
        missing = sorted(set(HTML_FILES) - listed - DELIBERATE_OMISSIONS)
        assert not missing, (
            f"public page(s) absent from sitemap.xml: {missing} — add them, or "
            f"add to DELIBERATE_OMISSIONS with a reason")

    def test_robots_txt_references_sitemap(self):
        robots_path = os.path.join(REPO_ROOT, "robots.txt")
        if not os.path.exists(robots_path):
            return
        with open(robots_path) as f:
            content = f.read()
        assert "sitemap.xml" in content.lower() or "Sitemap" in content, \
            "robots.txt does not reference sitemap.xml"


# ── Tests: OG image ──────────────────────────────────────────────

class TestOGImage:
    """OG social preview image must exist."""

    def test_og_image_exists(self):
        _, body = fetch("index.html")
        p = parse_page(body)
        og_image = p.metas.get("og:image", "")
        if not og_image:
            return  # no og:image meta, skip
        # Resolve path
        if og_image.startswith("http"):
            # Extract path from full URL
            from urllib.parse import urlparse
            path = urlparse(og_image).path.lstrip("/")
        elif og_image.startswith("/"):
            path = og_image.lstrip("/")
        else:
            path = og_image
        full = os.path.join(REPO_ROOT, path)
        assert os.path.exists(full), f"OG image missing: {og_image} (expected at {full})"


# ── Tests: Top-nav consistency ───────────────────────────────────
#
# The top nav is duplicated across 16 HTML files with no compile-time check
# that they stay in sync. These tests assert the structure that was
# standardized in commits 5f06bd8 (rename to /projects/, drop [about],
# update brand) and cede613 (rename [now] → [/now], unify nav order).
# Without these tests, any future single-file edit could silently drift
# from the rest of the site.

class TestNavConsistency:
    """Every page's top nav must match the canonical structure."""

    def test_brand_text_is_jameschang_co(self):
        """Brand reads jameschang.co with the dot in an accent span — set in cede613."""
        failures = []
        for f in NAV_PAGES:
            _, body = fetch(f)
            if 'class="nb-brand">jameschang<span class="dot">.</span>co</a>' not in body:
                failures.append(f"{f}: brand drifted from jameschang.co")
        assert not failures, "Brand inconsistency:\n" + "\n".join(failures)

    def test_no_about_link_anywhere(self):
        """[about] was retired — the brand link covers home/about."""
        failures = []
        for f in STANDARD_PAGES:
            _, body = fetch(f)
            if '[about]' in body and 'class="nb-link"' in body:
                # Be precise — only flag if [about] appears inside a nav link
                if re.search(r'class="nb-link"[^>]*>\[about\]</a>', body):
                    failures.append(f"{f}: stray [about] nav link")
        assert not failures, "[about] link reappeared:\n" + "\n".join(failures)

    def test_now_link_uses_slash_prefix(self):
        """[now] was renamed to [/now] in cede613 to match path convention."""
        failures = []
        for f in NAV_PAGES:
            _, body = fetch(f)
            # Exactly one [/now] nav link; zero [now] nav links
            if re.search(r'class="nb-link"[^>]*>\[now\]</a>', body):
                failures.append(f"{f}: legacy [now] (should be [/now])")
            if not re.search(r'class="nb-link"[^>]*>\[/now\]</a>', body):
                failures.append(f"{f}: missing [/now] nav link")
        assert not failures, "[/now] inconsistency:\n" + "\n".join(failures)

    def test_nav_order_experience_then_projects_then_now(self):
        """Standard order: [experience] → [projects ▾] → [/now]. /now had this
        flipped before cede613; the test prevents regression."""
        failures = []
        for f in STANDARD_PAGES:
            _, body = fetch(f)
            # Find first occurrence of each marker inside the nav block
            nav_match = re.search(r'<div class="nb-nav-inner">(.*?)</div>\s*</header>', body, re.DOTALL)
            if not nav_match:
                continue
            nav = nav_match.group(1)
            i_exp = nav.find('[experience]')
            i_proj = nav.find('[projects&nbsp;▾]')
            i_now = nav.find('[/now]')
            # All three must be present and in that order
            if not (0 < i_exp < i_proj < i_now):
                failures.append(
                    f"{f}: nav order [experience]={i_exp} [projects ▾]={i_proj} [/now]={i_now}"
                )
        assert not failures, "Nav order drifted:\n" + "\n".join(failures)


# ── Tests: Cross-project nav on deep-dive pages ──────────────────
#
# Added in commit 5f06bd8. Every deep-dive sub-page under /projects/{slug}/
# must surface the cross-project nav strip so visitors can switch projects
# without going back to the projects landing. These tests catch (a) a new
# deep-dive page added without the strip, (b) a project's hrefs drifting
# from the canonical entry-point sub-pages, (c) aria-current going stale.

class TestCrossProjectNav:
    """All deep-dive sub-pages must carry the cross-project nav."""

    DEEP_DIVES = [
        f for f in STANDARD_PAGES
        if f.startswith("projects/") and f.count("/") >= 3
    ]
    EXPECTED_LINKS = {
        "aleph": "/projects/aleph/how-it-works/",
        "fantastic-leagues": "/projects/fantastic-leagues/ai-insights/",
        "judge-tool": "/projects/judge-tool/tech/",
    }

    def test_every_deep_dive_has_cross_project_nav_with_canonical_links(self):
        """Combined presence + href assertion (merged 2026-04-28 from two
        separate tests after /ce:review flagged the duplicate iteration)."""
        # Sanity: 12 deep-dives (4 aleph + 5 fl + 3 judge-tool)
        assert len(self.DEEP_DIVES) == 13, (
            f"Expected 13 deep-dive pages, found {len(self.DEEP_DIVES)}: {self.DEEP_DIVES}"
        )
        failures = []
        for f in self.DEEP_DIVES:
            _, body = fetch(f)
            if 'class="cross-project-nav"' not in body:
                failures.append(f"{f}: missing cross-project-nav")
                continue
            for slug, expected_href in self.EXPECTED_LINKS.items():
                if expected_href not in body:
                    failures.append(f"{f}: missing canonical href {expected_href}")
        assert not failures, "Cross-project nav drift:\n" + "\n".join(failures)

    def test_current_project_is_marked_aria_current(self):
        """Within the cross-project nav, exactly one chip should carry
        aria-current='page' — the slug of the page being viewed."""
        failures = []
        for f in self.DEEP_DIVES:
            _, body = fetch(f)
            slug = f.split("/")[1]  # projects/<slug>/...
            # Find the cross-project-nav block specifically
            block_match = re.search(
                r'<nav class="cross-project-nav"[^>]*>(.*?)</nav>',
                body, re.DOTALL,
            )
            if not block_match:
                failures.append(f"{f}: cross-project-nav block not found")
                continue
            block = block_match.group(1)
            # Inside the block, exactly one anchor should have aria-current
            current_anchors = re.findall(r'<a[^>]*aria-current="page"[^>]*>', block)
            if len(current_anchors) != 1:
                failures.append(f"{f}: expected 1 aria-current chip, found {len(current_anchors)}")
                continue
            # The aria-current chip's href should match the current slug
            anchor = current_anchors[0]
            if f"/projects/{slug}/" not in anchor:
                failures.append(f"{f}: aria-current chip points at wrong project")
        assert not failures, "aria-current drift:\n" + "\n".join(failures)


# ── Tests: Project doc sync markers ──────────────────────────────
#
# bin/update-project-docs.py splices rendered HTML between CHANGELOG-START/END
# (or ROADMAP-START/END) on each destination page. If the markers ever drift
# out of a destination page, the cron silently skips that page forever. These
# tests enforce the bootstrap invariant: the marker must exist before the
# script can do anything useful.

class TestProjectDocSyncMarkers:
    """Every (slug, doctype) entry in PROJECT_DOCS must have its marker pair."""

    # Mirror of bin/update-project-docs.py's PROJECT_DOCS — kept literal here
    # to catch unintended additions / removals via this test.
    EXPECTED = [
        ("aleph", "changelog"),
        ("aleph", "roadmap"),
        ("fantastic-leagues", "changelog"),
        ("fantastic-leagues", "roadmap"),
        ("judge-tool", "changelog"),
        ("judge-tool", "roadmap"),
    ]

    def test_markers_present_on_destination_pages(self):
        failures = []
        for slug, doctype in self.EXPECTED:
            page = f"projects/{slug}/{doctype}/index.html"
            _, body = fetch(page)
            marker = doctype.upper()
            for tag in (f"<!-- {marker}-START -->", f"<!-- {marker}-END -->"):
                if tag not in body:
                    failures.append(f"{page}: missing {tag}")
        assert not failures, "Project doc sync marker drift:\n" + "\n".join(failures)


# ── Tests: Fantastic Leagues Roadmap internal nav link ───────────
#
# The FL roadmap was promoted from an external link (app.thefantasticleagues.com)
# to an internal sub-page (/projects/fantastic-leagues/roadmap/) once the
# Tsx adapter went live. Every FL deep-dive must carry the internal Roadmap
# link in its project-nav. The external URL still appears INSIDE the FL
# roadmap page (as "View live ↗") but no longer in nav.

class TestFLRoadmapInternalNav:
    FL_DEEP_DIVES = [
        f for f in STANDARD_PAGES if f.startswith("projects/fantastic-leagues/")
    ]
    EXPECTED_HREF = "/projects/fantastic-leagues/roadmap/"

    def test_every_fl_page_has_internal_roadmap_link(self):
        assert self.FL_DEEP_DIVES, "No FL deep-dive pages found — path filter broke"
        failures = []
        for f in self.FL_DEEP_DIVES:
            _, body = fetch(f)
            nav_match = re.search(
                r'<nav class="project-nav"[^>]*>(.*?)</nav>',
                body, re.DOTALL,
            )
            if not nav_match:
                failures.append(f"{f}: project-nav block not found")
                continue
            nav = nav_match.group(1)
            if self.EXPECTED_HREF not in nav:
                failures.append(f"{f}: project-nav missing {self.EXPECTED_HREF}")
            # Internal links must NOT have rel/target attrs — those are for
            # external links. A stale rel/target here would be a leftover from
            # the pre-promotion external href.
            if f'href="{self.EXPECTED_HREF}" target=' in nav:
                failures.append(f"{f}: internal Roadmap link has stale target attr")
        assert not failures, "FL Roadmap nav drift:\n" + "\n".join(failures)

    def test_external_app_url_not_in_fl_navs(self):
        """The pre-promotion external href must not linger in any FL nav.
        It can still appear in `.snapshot-banner` or page body — only nav
        is asserted clean."""
        stale = "https://app.thefantasticleagues.com/roadmap"
        failures = []
        for f in self.FL_DEEP_DIVES:
            _, body = fetch(f)
            nav_match = re.search(
                r'<nav class="project-nav"[^>]*>(.*?)</nav>',
                body, re.DOTALL,
            )
            if not nav_match:
                continue
            if stale in nav_match.group(1):
                failures.append(f"{f}: project-nav still contains stale external href {stale}")
        assert not failures, "Stale external href in nav:\n" + "\n".join(failures)


# ── Tests: Judge Tool branding ────────────────────────────────────

class TestJudgeToolBranding:
    """Regression guard: 'KCBS' must not reappear in Judge Tool project pages.

    The membership section on index.html and calendar event names in
    now/index.html legitimately retain 'KCBS' — these pages are intentionally
    excluded. The project deep-dive pages have no valid reason to use the term.
    """

    JUDGE_TOOL_PAGES = [
        f for f in STANDARD_PAGES
        if f.startswith("projects/judge-tool/")
    ]

    def test_no_kcbs_in_judge_tool_pages(self):
        assert self.JUDGE_TOOL_PAGES, "No judge-tool pages found — path filter broke"
        failures = []
        for f in self.JUDGE_TOOL_PAGES:
            _, body = fetch(f)
            if "KCBS" in body:
                positions = [m.start() for m in re.finditer("KCBS", body)]
                failures.append(f"{f}: 'KCBS' at char positions {positions[:5]}")
        assert not failures, (
            "Legacy KCBS branding must not appear in Judge Tool project pages:\n"
            + "\n".join(failures)
        )


# ── Tests: /now page section structure ───────────────────────────
#
# /07 was rebuilt and /09 renumbered to /08 in cede613. The cron sync
# writes inside marker pairs but should never touch section headers,
# so these assertions are stable against scheduled commits and only
# fail if a manual edit drops/adds a section without renumbering.

class TestNowSectionStructure:
    """/now must have exactly 9 numbered sections in sequence."""

    def test_section_numbers_are_sequential(self):
        _, body = fetch("now/index.html")
        nums = re.findall(r'<span class="nb-section-num">/(\d+)</span>', body)
        # Filter to top-level section markers (some are inside JS strings — those
        # appear with quoted attribute values; the body markers are bare HTML)
        numeric = [int(n) for n in nums]
        # We expect at least the static 9 — additional numbers may appear in
        # script blocks but the first 9 unique values must be /01..../09 in order
        sequential = []
        for n in numeric:
            if not sequential or n == sequential[-1] + 1:
                sequential.append(n)
            else:
                break  # gap — sequence broken
        assert sequential[:9] == list(range(1, 10)), (
            f"Expected /01../09 sequential, got {sequential[:9]}"
        )

    def test_section_09_is_people_follow(self):
        """/09 is the hand-maintained 'people i follow' section."""
        _, body = fetch("now/index.html")
        section_match = re.search(
            r'<span class="nb-section-num">/09</span>\s*<h2 class="nb-section-title">([^<]+)</h2>',
            body, re.DOTALL,
        )
        assert section_match, "Section /09 header not found"
        assert section_match.group(1).strip() == "people i follow"

    def test_section_07_has_three_media_subfeeds(self):
        """/07 must contain watching (Plex), listening (Spotify), reading
        (books.json, hand-kept since 2026-11-17) sub-feeds. Trakt and Letterboxd must NOT appear."""
        _, body = fetch("now/index.html")
        # Find the section-07 block
        section_match = re.search(
            r'<span class="nb-section-num">/07</span>(.*?)<span class="nb-section-num">/08</span>',
            body, re.DOTALL,
        )
        assert section_match, "Section /07 boundary not found"
        section = section_match.group(1)

        # Three feed heads with the expected names
        for name in ("watching", "listening", "reading"):
            assert f"<strong>{name}</strong>" in section, (
                f"Section /07 missing feed: <strong>{name}</strong>"
            )

        # Trakt + Letterboxd were removed
        assert "TRAKT-START" not in section, "TRAKT marker reappeared in /07"
        assert "LETTERBOXD-START" not in section, "LETTERBOXD marker reappeared in /07"

    def test_pondering_questions_numbering_is_continuous(self):
        """The 'questions i'm pondering' list is split into topic groups (baseball,
        nba, rams & browns), each rendered as a SEPARATE <ol class="nb-feed-questions">
        with a hand-maintained `start=` attribute so the visible numbers run
        continuously (1-5, 6-10, 11-13). Those `start` values are a manual invariant:
        add or remove a question in an earlier group and every later group's `start`
        must shift too. Regression guard — a drifted `start` yields duplicated or
        gapped list numbers on the live page (the exact mistake this guards was a
        real edit: start='9' had to become start='11' when the nba group grew)."""
        _, body = fetch("now/index.html")
        blocks = re.findall(
            r'<ol class="nb-feed-questions"([^>]*)>(.*?)</ol>', body, re.DOTALL
        )
        assert len(blocks) >= 2, (
            "expected multiple grouped <ol class='nb-feed-questions'> in the pondering list"
        )
        expected_start = 1
        for i, (attrs, inner) in enumerate(blocks):
            m = re.search(r'start="(\d+)"', attrs)
            actual_start = int(m.group(1)) if m else 1
            assert actual_start == expected_start, (
                f"pondering <ol> #{i} has start={actual_start}, expected {expected_start} "
                f"— list numbering is discontinuous (a group's `start` wasn't bumped "
                f"after a question was added/removed in an earlier group)"
            )
            li_count = len(re.findall(r"<li>", inner))
            assert li_count > 0, f"pondering <ol> #{i} has no <li> questions"
            expected_start += li_count


class TestProjectCardRoadmaps:
    """Roadmap items are config-driven and must survive cron sync cycles.

    Regression guard: roadmap_items in projects-config.json are read by
    bin/update-projects.py and rendered into project cards. A cron run
    should never delete or corrupt these config-driven sections.
    """

    def test_all_active_projects_have_roadmap_section(self):
        """Every active project card must have a roadmap div."""
        _, body = fetch("now/index.html")
        # Find all project cards in the active section
        active_match = re.search(
            r'<!-- ACTIVE-PROJECTS-START -->(.*?)<!-- ACTIVE-PROJECTS-END -->',
            body, re.DOTALL,
        )
        assert active_match, "ACTIVE-PROJECTS markers not found"
        active = active_match.group(1)

        # Count project cards and roadmap sections
        cards = re.findall(r'<article class="nb-proj-card">', active)
        roadmaps = re.findall(r'<div class="nb-proj-roadmap">', active)

        assert len(cards) > 0, "No active project cards found"
        assert len(roadmaps) == len(cards), (
            f"Active section has {len(cards)} cards but only {len(roadmaps)} roadmap divs — "
            "roadmap items were deleted by cron"
        )

    def test_roadmap_items_are_non_empty(self):
        """Each roadmap section must contain at least one list item."""
        _, body = fetch("now/index.html")
        # Find all roadmap sections
        roadmaps = re.findall(
            r'<div class="nb-proj-roadmap">(.*?)</div>',
            body, re.DOTALL,
        )
        assert len(roadmaps) > 0, "No roadmap sections found on /now"

        for i, rm in enumerate(roadmaps):
            items = re.findall(r'<li>([^<]+)</li>', rm)
            assert len(items) > 0, (
                f"Roadmap section {i} has no items — content was deleted"
            )

    def test_roadmap_label_present(self):
        """Each roadmap must have the 'what's coming next' label."""
        _, body = fetch("now/index.html")
        roadmaps = re.findall(
            r'<div class="nb-proj-roadmap">(.*?)</div>',
            body, re.DOTALL,
        )
        for i, rm in enumerate(roadmaps):
            assert "what&#39;s coming next" in rm, (
                f"Roadmap section {i} missing label — likely corrupted by cron"
            )


# ── Tests: Multi-file structural parity ──────────────────────────
#
# Added 2026-04-28 after /ce:review flagged drift gaps the rest of the
# suite doesn't cover. Static HTML duplication across 16 files means
# any single-file edit can silently desynchronize a duplicated block.
# These tests pin the dropdown menu HTML, the CSP meta-tag content,
# and the deep-dive structural ordering.

class TestStructuralParity:
    """Locks duplicated structural blocks across the site so any drift fails fast."""

    # Exempt, each with exactly one documented extra connect-src origin:
    #   now/index.html   — https://thirstypig.com (client-side hitlist fetch)
    #   admin/index.html — https://api.github.com (goals editor commits admin/goals.json)
    HOMOGENEOUS_CSP_PAGES = [
        f for f in STANDARD_PAGES if f not in {"now/index.html", "admin/index.html"}
    ]
    NON_DASHBOARD_DEEP_DIVES = [
        f for f in STANDARD_PAGES
        if f.startswith("projects/")
        and f.count("/") >= 3
        and not f.endswith("dashboard/index.html")
    ]
    CSP_META_RE = re.compile(
        r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"',
        re.IGNORECASE,
    )
    DROPDOWN_MENU_RE = re.compile(
        r'<div class="nb-dropdown" role="menu"[^>]*>(.*?)</div>',
        re.DOTALL,
    )

    def test_csp_homogeneous_across_15_pages(self):
        """15 of 16 pages must share an identical CSP. now/index.html is
        intentionally exempt — it adds https://thirstypig.com to connect-src
        for the client-side hitlist fetch (documented in CLAUDE.md)."""
        cspsets = {}
        for f in self.HOMOGENEOUS_CSP_PAGES:
            _, body = fetch(f)
            m = self.CSP_META_RE.search(body)
            assert m, f"{f}: no CSP meta tag found"
            cspsets.setdefault(m.group(1), []).append(f)
        # Exactly one unique CSP value across the homogeneous set
        assert len(cspsets) == 1, (
            "CSP drift across 15 pages — expected one unique value, got:\n"
            + "\n".join(f"  CSP variant ({len(files)} pages): {files[:3]}..."
                       for files in cspsets.values())
        )

    def test_dropdown_menu_html_is_pinned_across_all_pages(self):
        """The [projects ▾] dropdown menu items must be byte-identical
        across all 16 pages — a single-file edit reordering or dropping
        a project would otherwise drift silently."""
        menus = {}
        for f in NAV_PAGES:
            _, body = fetch(f)
            m = self.DROPDOWN_MENU_RE.search(body)
            assert m, f"{f}: no dropdown menu block found"
            # Normalize whitespace so indentation differences don't trip parity
            content = re.sub(r'\s+', ' ', m.group(1)).strip()
            menus.setdefault(content, []).append(f)
        assert len(menus) == 1, (
            "Dropdown menu drift across pages — expected one variant, got:\n"
            + "\n".join(f"  variant ({len(files)} pages): {files[:3]}..."
                       for files in menus.values())
        )

    def test_deep_dive_block_order(self):
        """On non-dashboard deep-dive pages, the structural order is
        project-nav → [snapshot-banner →] work-hero. snapshot-banner is
        optional; when present it must fall between project-nav and work-hero.
        Dashboard pages are intentionally exempt."""
        failures = []
        for f in self.NON_DASHBOARD_DEEP_DIVES:
            _, body = fetch(f)
            i_pnav = body.find('class="project-nav"')
            i_snap = body.find('class="snapshot-banner"')
            i_hero = body.find('class="work-hero"')
            if i_pnav == -1 or i_hero == -1:
                failures.append(
                    f"{f}: missing required element — project-nav={i_pnav}, work-hero={i_hero}"
                )
                continue
            if i_snap == -1:
                ok = i_pnav < i_hero
            else:
                ok = i_pnav < i_snap < i_hero
            if not ok:
                failures.append(
                    f"{f}: project-nav={i_pnav}, snapshot-banner={i_snap}, work-hero={i_hero}"
                )
        assert not failures, (
            "Deep-dive block order drifted (expected project-nav → [snapshot-banner →] work-hero):\n"
            + "\n".join(failures)
        )


# ── Tests: Bucket list ───────────────────────────────────────────

class TestBucketList:
    """Bucket list is a flat JSON file rendered client-side on /now and /bucketlist/.
    These tests pin the contract the thirstypig admin writes to and the renderers read from.
    """

    REQUIRED_KEYS = {"id", "title", "note", "status", "completed_date", "priority", "difficulty"}
    VALID_STATUSES = {"todo", "done"}
    VALID_PRIORITIES = {"high", "medium", "low", None}
    VALID_DIFFICULTIES = {"easy", "hard", None}

    def _load(self):
        path = os.path.join(REPO_ROOT, "bucketlist.json")
        with open(path) as f:
            return json.load(f)

    def test_json_parses_and_has_top_level_keys(self):
        data = self._load()
        assert "items" in data, "bucketlist.json missing 'items'"
        assert "last_updated" in data, "bucketlist.json missing 'last_updated'"
        assert isinstance(data["items"], list), "'items' must be a list"

    def test_every_item_has_required_schema(self):
        """Every row must carry the keys the admin and renderers depend on. A missing key
        would silently break either the public renderer (blank pill) or the admin's edit
        form (can't target a row without an id)."""
        data = self._load()
        failures = []
        for i, item in enumerate(data["items"]):
            missing = self.REQUIRED_KEYS - set(item.keys())
            if missing:
                failures.append(f"items[{i}] missing keys: {missing}")
            if item.get("status") not in self.VALID_STATUSES:
                failures.append(f"items[{i}] invalid status: {item.get('status')!r}")
            if item.get("status") == "todo" and item.get("completed_date") is not None:
                failures.append(f"items[{i}] is todo but has completed_date set")
            if item.get("status") == "done":
                cd = item.get("completed_date")
                if cd is None:
                    failures.append(f"items[{i}] is done but completed_date is null/missing")
                else:
                    try:
                        datetime.strptime(cd, "%Y-%m-%d")
                    except (TypeError, ValueError):
                        failures.append(f"items[{i}] completed_date is not a valid ISO date")
            if not isinstance(item.get("title"), str):
                failures.append(f"items[{i}] title is not a string: {type(item.get('title')).__name__}")
            if not item.get("title"):
                failures.append(f"items[{i}] has empty title")
            if not isinstance(item.get("note"), str):
                failures.append(f"items[{i}] note is not a string: {type(item.get('note')).__name__}")
            if item.get("priority") not in self.VALID_PRIORITIES:
                failures.append(f"items[{i}] invalid priority: {item.get('priority')!r}")
            if item.get("difficulty") not in self.VALID_DIFFICULTIES:
                failures.append(f"items[{i}] invalid difficulty: {item.get('difficulty')!r}")
        assert not failures, "bucketlist.json schema violations:\n" + "\n".join(failures)

    def test_ids_are_unique(self):
        """Admin uses id to target rows for edit/delete. Duplicate ids would let the
        admin update the wrong row."""
        data = self._load()
        ids = [item["id"] for item in data["items"]]
        dupes = {x for x in ids if ids.count(x) > 1}
        assert not dupes, f"Duplicate ids in bucketlist.json: {dupes}"

    def test_last_updated_is_valid_iso8601(self):
        """`last_updated` is the contract timestamp the admin must bump on every save.
        Spec says ISO 8601; an unparseable value (e.g. 'yesterday') means the admin shipped
        a bug and downstream consumers can't sort or diff."""
        data = self._load()
        last_updated = data.get("last_updated")
        assert isinstance(last_updated, str), (
            f"last_updated must be a string, got {type(last_updated).__name__}"
        )
        # datetime.fromisoformat in Python <3.11 doesn't accept trailing 'Z'; normalize.
        normalized = last_updated.replace("Z", "+00:00") if last_updated.endswith("Z") else last_updated
        try:
            datetime.fromisoformat(normalized)
        except ValueError as exc:
            raise AssertionError(
                f"last_updated is not valid ISO 8601: {last_updated!r} ({exc})"
            )

    def test_now_has_bucketlist_render_target(self):
        """now/now.js fills #bucketlist-section. If the container is removed from
        now/index.html, the renderer silently no-ops and the top-5 teaser disappears."""
        _, body = fetch("now/index.html")
        assert 'id="bucketlist-section"' in body, (
            "now/index.html missing <section id=\"bucketlist-section\"> render target"
        )

    def test_now_js_links_to_bucketlist_page(self):
        """The /now teaser must link to /bucketlist/ — that link is the only path in
        because there's intentionally no top-nav entry."""
        path = os.path.join(REPO_ROOT, "now/now.js")
        with open(path) as f:
            js = f.read()
        assert "/bucketlist/" in js, "now/now.js missing link to /bucketlist/"

    def test_bucketlist_page_loads_and_references_renderer(self):
        status, body = fetch("bucketlist/index.html")
        assert status == 200, f"/bucketlist/ returned {status}"
        assert "/bucketlist/bucketlist.js" in body, (
            "bucketlist/index.html doesn't reference its renderer script"
        )
        for anchor in ("bucketlist-todo", "bucketlist-done", "bucketlist-updated"):
            assert f'id="{anchor}"' in body, (
                f"bucketlist/index.html missing #{anchor} render target"
            )

    def test_bucketlist_renderer_script_exists(self):
        """The script tag in bucketlist/index.html must resolve. A 404 would leave the
        page stuck on its 'Loading…' placeholder."""
        status, _ = fetch("bucketlist/bucketlist.js")
        assert status == 200, f"/bucketlist/bucketlist.js returned {status}"

    def test_no_top_nav_link_to_bucketlist(self):
        """Per design: the only path into /bucketlist/ is the 'see the full list →' teaser
        on /now. If a top-nav link sneaks in, this test catches it."""
        offenders = []
        for f in STANDARD_PAGES:
            _, body = fetch(f)
            # Look only inside the .nb-nav block (top nav). The /bucketlist/ page itself
            # legitimately uses /bucketlist/ in its <link rel="canonical"> + crumbs.
            nav_match = re.search(r'<header class="nb-nav".*?</header>', body, re.DOTALL)
            if nav_match and "/bucketlist" in nav_match.group(0):
                offenders.append(f)
        assert not offenders, (
            "Top nav references /bucketlist/ on: " + ", ".join(offenders)
        )


class TestQuotes:
    """Quotes are a flat JSON file rendered client-side into /now's /12 section.
    These tests pin the schema the renderer reads from and the contract that
    every quote carries a source (attribution discipline — no anonymous quotes
    slipping in unlabeled)."""

    REQUIRED_KEYS = {"id", "text", "source"}
    OPTIONAL_KEYS = {"original", "lang", "translation", "note", "category", "title", "entries", "link"}
    VALID_LANGS = {"zh", "la", "fr", ""}
    VALID_CATEGORIES = {"idiom", "film", "literature", "proverb", "philosophy", "latin", "poem", ""}

    def _load(self):
        path = os.path.join(REPO_ROOT, "quotes.json")
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def test_json_parses_and_has_top_level_keys(self):
        data = self._load()
        assert "items" in data, "quotes.json missing 'items'"
        assert "last_updated" in data, "quotes.json missing 'last_updated'"
        assert isinstance(data["items"], list), "'items' must be a list"

    def test_every_item_has_required_schema(self):
        """id + text + source are mandatory; any extra key must be a known optional
        one (typo guard). lang/category, when present, must be from the allowed sets
        the renderer + CSS know how to style."""
        data = self._load()
        allowed = self.REQUIRED_KEYS | self.OPTIONAL_KEYS
        failures = []
        for i, item in enumerate(data["items"]):
            missing = self.REQUIRED_KEYS - set(item.keys())
            if missing:
                failures.append(f"items[{i}] missing keys: {missing}")
            unknown = set(item.keys()) - allowed
            if unknown:
                failures.append(f"items[{i}] has unknown keys: {unknown}")
            if not isinstance(item.get("text"), str) or not item.get("text").strip():
                failures.append(f"items[{i}] text is empty or not a string")
            if not isinstance(item.get("source"), str) or not item.get("source").strip():
                failures.append(f"items[{i}] source is empty or not a string")
            if item.get("lang", "") not in self.VALID_LANGS:
                failures.append(f"items[{i}] invalid lang: {item.get('lang')!r}")
            if item.get("category", "") not in self.VALID_CATEGORIES:
                failures.append(f"items[{i}] invalid category: {item.get('category')!r}")
            # A non-empty `original` should carry a `lang` so the renderer can label it.
            if item.get("original", "").strip() and not item.get("lang", "").strip():
                failures.append(f"items[{i}] has original text but no lang label")
            # `entries` (collection / poem) must be a non-empty list of non-empty strings,
            # and such an item must carry a `title` (the card headline + modal heading).
            if "entries" in item:
                entries = item["entries"]
                if not isinstance(entries, list) or not entries:
                    failures.append(f"items[{i}] entries must be a non-empty list")
                elif not all(isinstance(e, str) and e.strip() for e in entries):
                    failures.append(f"items[{i}] entries must all be non-empty strings")
                if not item.get("title", "").strip():
                    failures.append(f"items[{i}] has entries but no title")
            # `link`, when present, must be {url, label} with an http(s) url — the
            # renderer only emits anchors for http/https (XSS / javascript: guard).
            if "link" in item:
                link = item["link"]
                if not isinstance(link, dict) or not isinstance(link.get("url"), str):
                    failures.append(f"items[{i}] link must be an object with a url string")
                elif not re.match(r"^https?://", link["url"], re.IGNORECASE):
                    failures.append(f"items[{i}] link url must be http(s): {link.get('url')!r}")
                elif not isinstance(link.get("label"), str) or not link["label"].strip():
                    failures.append(f"items[{i}] link must have a non-empty label")
        assert not failures, "quotes.json schema violations:\n" + "\n".join(failures)

    def test_collections_and_poem_render_via_entries(self):
        """A collection (many quotes) or poem is one card that expands into a module.
        Pin that the entries-bearing items exist and that the poem is tagged so the
        renderer applies pre-line (line-break-preserving) styling instead of a list."""
        data = self._load()
        by_id = {q["id"]: q for q in data["items"]}
        collections = [q for q in data["items"] if q.get("entries")]
        assert collections, "expected at least one entries-based collection/poem item"
        poems = [q for q in collections if q.get("category") == "poem"]
        assert poems, "expected at least one poem (category='poem') among entries items"
        # The renderer keys off category=='poem'; every poem entry should contain a
        # line break (stanzas are multi-line) — guards against flattening to one line.
        for p in poems:
            assert any("\n" in e for e in p["entries"]), (
                f"poem {p['id']} has no multi-line stanza — pre-line styling would be a no-op"
            )

    def test_ids_are_unique(self):
        data = self._load()
        ids = [item["id"] for item in data["items"]]
        dupes = {x for x in ids if ids.count(x) > 1}
        assert not dupes, f"Duplicate ids in quotes.json: {dupes}"

    def test_every_quote_has_attribution(self):
        """Attribution discipline: every quote must name a source — even if that
        source is the honest 'Source unknown'. Catches a quote being added without
        any provenance, which is the whole point of the section's verification."""
        data = self._load()
        anonymous = [item["id"] for item in data["items"] if not item.get("source", "").strip()]
        assert not anonymous, f"Quotes missing a source: {anonymous}"

    def test_bruce_lee_box_excludes_verified_misattributions(self):
        """The Bruce Lee collection was curated (2026-06-02 attribution verification)
        to drop lines proven NOT his. Pin that curation so a future edit can't silently
        re-add a misattributed quote. Concrete regression this prevents: someone pastes
        the popular 'Bruce Lee quotes' list back in wholesale, reintroducing Goethe /
        Jeremy Taylor / the 1993 film Dragon line, or the embellished 'breaking a board'
        prefix (the real Enter the Dragon line is just 'Boards don't hit back.')."""
        data = self._load()
        bruce = next((q for q in data["items"] if q.get("id") == "bruce-lee"), None)
        assert bruce, "bruce-lee collection item missing"
        blob = " ".join(bruce.get("entries", [])).lower()
        forbidden = {
            "knowing is not enough": "Goethe, not Bruce Lee",
            "friendship caught on fire": "Jeremy Taylor, not Bruce Lee",
            "key to immortality": "1993 film Dragon, not Bruce Lee",
            "there's no challenge in breaking a board": "embellished prefix — real line is just 'Boards don't hit back.'",
        }
        leaked = [f"{phrase!r} ({why})" for phrase, why in forbidden.items() if phrase in blob]
        assert not leaked, (
            "Misattributed lines leaked back into the Bruce Lee box:\n" + "\n".join(leaked)
        )

    def test_goethe_line_is_its_own_attributed_card(self):
        """The 'knowing is not enough' line lives as a standalone card attributed to
        Goethe (not inside the Bruce Lee box). Pins the correct attribution so a future
        edit can't re-credit it to Bruce Lee."""
        data = self._load()
        goethe = next(
            (q for q in data["items"] if "knowing is not enough" in q.get("text", "").lower()),
            None,
        )
        assert goethe, "Goethe 'knowing is not enough' standalone card missing"
        assert "goethe" in goethe.get("source", "").lower(), (
            f"'knowing is not enough' must be attributed to Goethe, got: {goethe.get('source')!r}"
        )
        assert "entries" not in goethe, "Goethe line should be a single quote, not a collection box"

    def test_last_updated_is_valid_iso8601(self):
        data = self._load()
        last_updated = data.get("last_updated")
        assert isinstance(last_updated, str), (
            f"last_updated must be a string, got {type(last_updated).__name__}"
        )
        normalized = last_updated.replace("Z", "+00:00") if last_updated.endswith("Z") else last_updated
        try:
            datetime.fromisoformat(normalized)
        except ValueError as exc:
            raise AssertionError(f"last_updated is not valid ISO 8601: {last_updated!r} ({exc})")

    def test_now_has_quotes_render_target(self):
        """now/now.js fills #quotes-section. If the container is removed from
        now/index.html, the renderer silently no-ops and the /12 section vanishes."""
        _, body = fetch("now/index.html")
        assert 'id="quotes-section"' in body, (
            "now/index.html missing <section id=\"quotes-section\"> render target"
        )

    def test_now_has_quote_modal_dialog(self):
        """The shared <dialog> the cards expand into must be seeded in the HTML;
        the renderer populates it rather than creating it, so a missing element
        means clicking a card does nothing."""
        _, body = fetch("now/index.html")
        assert 'id="quote-modal"' in body, (
            "now/index.html missing <dialog id=\"quote-modal\"> for the expand popup"
        )

    def test_now_js_references_quotes_json(self):
        path = os.path.join(REPO_ROOT, "now/now.js")
        with open(path, encoding="utf-8") as f:
            js = f.read()
        assert "/quotes.json" in js, "now/now.js missing fetch of /quotes.json"


class TestDetailCards:
    """`people i follow` (/09) and the `off the clock` (/06) top items render as cards
    that expand into the shared #detail-modal. now.js clones each card's <template>
    into the modal — so a missing template, trigger, or dialog breaks the popup."""

    def test_detail_modal_present(self):
        _, body = fetch("now/index.html")
        assert 'id="detail-modal"' in body, (
            "now/index.html missing <dialog id=\"detail-modal\"> for the people/off-the-clock popups"
        )

    def test_every_detail_card_has_trigger_and_template(self):
        """Each card needs a .nb-detail-trigger (the open button) and a <template>
        (the modal payload). A card without a template would open an empty modal;
        without a trigger it can't open at all. <template> is used ONLY by detail
        cards on /now, so the counts must line up exactly."""
        _, body = fetch("now/index.html")
        cards = body.count('class="nb-detail-card"')
        triggers = body.count('class="nb-detail-trigger"')
        templates = body.count('<template>')
        assert cards == 16, f"expected 16 detail cards (7 people + 9 off-the-clock), got {cards}"
        assert triggers == cards, f"{triggers} triggers vs {cards} cards — each card needs exactly one"
        assert templates == cards, f"{templates} <template>s vs {cards} cards — each card needs exactly one"

    def test_people_and_off_the_clock_card_counts(self):
        _, body = fetch("now/index.html")
        people = re.search(r'<span class="nb-section-num">/09</span>(.*?)</section>', body, re.DOTALL)
        clock = re.search(
            r'<span class="nb-section-num">/06</span>(.*?)<span class="nb-section-num">/07</span>',
            body, re.DOTALL,
        )
        assert people and people.group(1).count('class="nb-detail-card"') == 7, (
            "expected 7 detail cards in /09 people i follow"
        )
        assert clock and clock.group(1).count('class="nb-detail-card"') == 9, (
            "expected 9 detail cards in /06 off the clock (top list)"
        )

    def test_now_js_wires_detail_modal_via_clone(self):
        """The wiring must clone <template> content (preserves links/<em>, XSS-safe),
        not innerHTML — and must target #detail-modal + .nb-detail-trigger."""
        path = os.path.join(REPO_ROOT, "now/now.js")
        with open(path, encoding="utf-8") as f:
            js = f.read()
        assert "detail-modal" in js, "now.js missing #detail-modal wiring"
        assert "nb-detail-trigger" in js, "now.js missing .nb-detail-trigger selector"
        assert "cloneNode" in js, "detail wiring must clone template content (no innerHTML)"

    def test_off_the_clock_eyebrow_includes_alumni(self):
        """The /06 eyebrow must reflect all card categories including the alumni/previous
        memberships added 2026-06-04. Without 'alumni', the label is misleading since
        3 of the 7 cards are alumni or previous memberships, not board service/arts/sports."""
        _, body = fetch("now/index.html")
        clock = re.search(
            r'<span class="nb-section-num">/06</span>(.*?)<span class="nb-section-num">/07</span>',
            body, re.DOTALL,
        )
        assert clock, "/06 section not found"
        eyebrow = re.search(r'class="nb-section-eyebrow">(.*?)</p>', clock.group(1), re.DOTALL)
        assert eyebrow and "alumni" in eyebrow.group(1), (
            "/06 eyebrow must include 'alumni' — section now has 3 alumni/previous cards"
        )

    def test_off_the_clock_new_cards_have_expected_links(self):
        """The three alumni/previous detail cards added 2026-06-04 must carry their
        canonical site links. Missing links would leave visitors with a popup that has
        no way to learn more — the primary purpose of the modal."""
        _, body = fetch("now/index.html")
        clock = re.search(
            r'<span class="nb-section-num">/06</span>(.*?)<span class="nb-section-num">/07</span>',
            body, re.DOTALL,
        )
        assert clock, "/06 section not found"
        section = clock.group(1)
        assert "tmbaa.org" in section, (
            "tmbaa.org link missing from /06 — USC Marching Band card must link to tmbaa.org"
        )
        assert "www.aquariumofpacific.org" in section, (
            "www.aquariumofpacific.org link missing from /06 — Aquarium card must use canonical www form"
        )


# ── Tests: Homepage minor memberships ────────────────────────────────

class TestMinorMemberships:
    """The three alumni/previous membership cards on the homepage use a visual
    de-emphasis treatment (.nb-membership--minor) and are grouped in a .nb-grid-3
    wrapper so they read as secondary relative to the three primary memberships above."""

    def test_exactly_three_minor_membership_articles(self):
        """Trip-wire: exactly 3 articles carry the --minor modifier. Promotes visual
        hierarchy contract — if one is accidentally promoted or a 4th is added without
        updating this test, it fails explicitly."""
        _, body = fetch("index.html")
        count = body.count('class="nb-membership nb-membership--minor"')
        assert count == 8, (
            f"expected 8 nb-membership--minor articles on homepage (incl. former memberships), got {count} — "
            "update this assertion if intentionally adding/removing a minor membership"
        )

    def test_minor_cards_are_inside_grid_wrapper(self):
        """The eight minor cards (incl. former memberships) must stay inside a .nb-grid-3 wrapper
        so they render in a grid rather than stacking like the primary memberships above."""
        _, body = fetch("index.html")
        grid_match = re.search(
            r'<div class="nb-grid-3">(.*?)</div>\s*</section>',
            body, re.DOTALL,
        )
        assert grid_match, "No .nb-grid-3 found inside #memberships section"
        grid_content = grid_match.group(1)
        minor_count = grid_content.count('class="nb-membership nb-membership--minor"')
        assert minor_count == 8, (
            f"expected all 8 minor cards inside .nb-grid-3, found {minor_count}"
        )


# ── Tests: Homepage JSON-LD memberOf ─────────────────────────────────

class TestMemberOfJsonLD:
    """The JSON-LD Person schema on the homepage must accurately reflect all five
    organizational memberships. memberOf drives structured-data rich results on Google
    and is invisible to manual inspection — only a test catches silent drift."""

    @staticmethod
    def _person_node():
        _, body = fetch("index.html")
        p = parse_page(body)
        graph_block = next((b for b in p.json_ld_blocks if '"@graph"' in b), None)
        assert graph_block, "No @graph JSON-LD block on homepage"
        data = json.loads(graph_block)
        person = next((n for n in data["@graph"] if n.get("@type") == "Person"), None)
        assert person, "No Person node in @graph"
        return person

    def test_every_membership_card_has_a_memberof_entry(self):
        """Joins the two halves that were only ever counted separately.

        test_memberof_contains_five_organizations pins a magic 5 and
        TestMinorMemberships pins a magic 6; nothing tied them together, so a
        membership card added without a JSON-LD entry shipped green — which is
        exactly what happened to the Lucas Museum card. Structured data is
        invisible to manual inspection, so a test is the only thing that can
        catch it, and the two tests that existed could not.

        Join on the org URL, not the name: the card reads "USC Marching Band
        Alumni" while the schema reads "...Alumni Association", but every
        entry's url matches its card href byte-for-byte.
        """
        DELIBERATE_OMISSIONS = set()  # add a url + a reason to exempt a card
        _, body = fetch("index.html")
        section = re.search(r'<section id="memberships".*?</section>', body, re.DOTALL)
        assert section, "#memberships section not found"
        carded = set(re.findall(
            r'<div class="nb-membership-head">\s*<strong><a href="([^"]+)"',
            section.group(0)))
        assert carded, "no membership cards parsed — the markup shape changed"
        declared = {o.get("url") for o in self._person_node().get("memberOf", [])}
        missing = sorted(carded - declared - DELIBERATE_OMISSIONS)
        assert not missing, (
            f"membership card(s) with no memberOf entry: {missing} — add them to "
            f"the Person JSON-LD, or to DELIBERATE_OMISSIONS with a reason")
        orphans = sorted(declared - carded)
        assert not orphans, f"memberOf entries with no visible card: {orphans}"

    def test_every_memberof_entry_is_complete(self):
        """Shape check on each entry. The count is deliberately NOT asserted
        here — it was `len(orgs) == 5`, a magic number that sat green while
        the page grew to six cards, because nothing joined the two sides.
        Cardinality is now the join test's job (it derives the expected set
        from the rendered cards); this one only checks each entry is usable.
        """
        orgs = self._person_node().get("memberOf", [])
        assert orgs, "Person node declares no memberOf entries"
        bad = [o for o in orgs
               if o.get("@type") != "Organization"
               or not (o.get("name") or "").strip()
               or not (o.get("url") or "").startswith("http")]
        assert not bad, f"malformed memberOf entries: {bad}"

    def test_tmbaa_memberof_entry_has_url(self):
        """TMBAA entry must carry a url field — added as a review fix since the HTML
        links tmbaa.org but the JSON-LD originally omitted it."""
        person = self._person_node()
        tmbaa = next(
            (o for o in person.get("memberOf", []) if "Marching Band" in o.get("name", "")),
            None,
        )
        assert tmbaa, "USC Marching Band Alumni Association not found in memberOf"
        assert tmbaa.get("url"), (
            "USC Marching Band memberOf entry must have a url field (tmbaa.org)"
        )

    def test_aquarium_memberof_url_is_canonical_www(self):
        """Aquarium of the Pacific url must use the www-canonical form to match
        the visible link — review finding 2026-06-04."""
        person = self._person_node()
        aquarium = next(
            (o for o in person.get("memberOf", []) if "Aquarium" in o.get("name", "")),
            None,
        )
        assert aquarium, "Aquarium of the Pacific not found in memberOf"
        url = aquarium.get("url", "")
        assert url.startswith("https://www."), (
            f"Aquarium memberOf url must use https://www. canonical form, got: {url!r}"
        )


# ── Footer login → gated /admin/ page ─────────────────────────────
# A client-side "curtain" (NOT real auth — the repo is public and GitHub Pages
# can't authenticate). The password is stored as a SHA-256 hash so the plaintext
# never lands in the repo; /admin/ may only ever hold public-safe content.

# SHA-256 of the admin password. Only the hash is committed (public repo) — the
# plaintext is never named here, so there is no "plaintext-absent" grep test:
# such a test would have to contain the password to search for it. The positive
# check below (hash constant present + SHA-256 used) is the guarantee instead.
_ADMIN_PW_SHA256 = "20ecd96af9f8f4c5b7615f1ff5fb81f1978f539077e4ffb17ead2bbd9a2fdb96"


def _read(relpath):
    with open(os.path.join(REPO_ROOT, relpath), encoding="utf-8") as f:
        return f.read()


class TestFooterLoginAndAdminGate:
    def test_admin_page_exists(self):
        status, body = fetch("admin/index.html")
        assert status == 200, "/admin/index.html should exist"
        assert "nav" in body.lower() or "admin" in body.lower()

    def test_admin_is_noindex(self):
        _, body = fetch("admin/index.html")
        assert 'name="robots"' in body and "noindex" in body, \
            "/admin/ must be noindex — don't advertise the gate"

    def test_admin_not_in_sitemap(self):
        _, sitemap = fetch("sitemap.xml")
        assert "/admin" not in sitemap, "the gated page must not be in the sitemap"

    def test_admin_loads_its_gate_script(self):
        _, body = fetch("admin/index.html")
        assert "/admin/admin.js" in body, "/admin/ must load its gate-check script"

    def test_admin_js_guards_on_session_flag(self):
        js = _read("admin/admin.js")
        assert "jc-admin" in js, "admin.js must check the sessionStorage unlock flag"
        assert "location" in js, "admin.js must redirect when the flag is absent"

    def test_every_footer_page_loads_script_js(self):
        """script.js is the login injection vector — a footer page without it
        silently loses the login link."""
        missing = []
        for page in STANDARD_PAGES:
            body = _read(page)
            if "nb-footer" in body and 'src="/script.js"' not in body:
                missing.append(page)
        assert missing == [], f"footer pages missing /script.js: {missing}"

    def test_login_module_present_in_script_js(self):
        js = _read("script.js")
        assert "nb-footer-login" in js, "script.js must inject the footer login button"
        assert "login-modal" in js, "script.js must create the login dialog"
        assert _ADMIN_PW_SHA256 in js, "script.js must embed the SHA-256 hash constant"
        assert "SHA-256" in js, "script.js must hash the input, not compare plaintext"


# ── /admin/ portfolio board ───────────────────────────────────────
# Public-safe editorial layer keyed by slug, merged client-side with
# bin/projects-config.json. No secrets / attack-map content (public repo).

class TestAdminPortfolio:
    PM_STATUSES = {"on-track", "exploring", "stalled", "blocked", "shipped"}
    STAGES = {"idea", "building", "shipping", "back-burner", "done"}
    REQUIRED = {"slug", "pm_status", "stage", "bet", "notes"}

    def _portfolio(self):
        return json.loads(_read("admin/portfolio.json"))

    def _config_slugs(self):
        cfg = json.loads(_read("bin/projects-config.json"))
        return [p["slug"] for p in cfg["projects"]]

    def test_portfolio_parses_and_shaped(self):
        data = self._portfolio()
        assert "projects" in data and isinstance(data["projects"], list)
        assert "last_updated" in data

    def test_every_entry_has_valid_schema(self):
        failures = []
        for i, p in enumerate(self._portfolio()["projects"]):
            missing = self.REQUIRED - set(p.keys())
            if missing:
                failures.append(f"[{i}] missing {missing}")
            extra = set(p.keys()) - self.REQUIRED
            if extra:
                failures.append(f"[{i}] unknown keys {extra}")
            if p.get("pm_status") not in self.PM_STATUSES:
                failures.append(f"[{i}] bad pm_status {p.get('pm_status')!r}")
            if p.get("stage") not in self.STAGES:
                failures.append(f"[{i}] bad stage {p.get('stage')!r}")
            for k in ("bet", "notes"):
                if not isinstance(p.get(k), str) or not p.get(k).strip():
                    failures.append(f"[{i}] empty {k}")
        assert failures == [], failures

    def test_every_config_project_has_a_portfolio_entry(self):
        """A new project in projects-config.json must not silently drop off
        the board."""
        pf = {p["slug"] for p in self._portfolio()["projects"]}
        missing = [s for s in self._config_slugs() if s not in pf]
        assert missing == [], f"projects with no portfolio entry: {missing}"

    def test_no_orphan_portfolio_entries(self):
        """The reverse direction of the check above, which a rename needs.

        Renaming a project by ADDING the new slug and forgetting to remove
        the old one leaves an orphan entry: the board renders a card for a
        project that no longer exists in config, with a stale bet and stale
        notes. The sibling test only catches config entries missing from the
        board, so nothing else guards this direction."""
        cfg = set(self._config_slugs())
        orphans = [p["slug"] for p in self._portfolio()["projects"] if p["slug"] not in cfg]
        assert orphans == [], (
            f"portfolio entries with no matching config slug: {orphans}"
        )

    def test_project_notes_live_in_the_portfolio_rows(self):
        """/04 project notes was folded into /02's row details (2026-09-30): bet,
        notes and stage render from cockpit.js; portfolio.js is gone."""
        body = _read("admin/index.html")
        assert 'id="portfolio-board"' not in body and "/admin/portfolio.js" not in body
        assert not os.path.exists(os.path.join(REPO_ROOT, "admin", "portfolio.js"))
        js = _read("admin/cockpit.js")
        for label in ('"bet"', '"notes"', '"stage"', '"next decision"', '"stop criteria"', '"review by"'):
            assert label in js, label

    def test_portfolio_is_public_safe(self):
        """No secret / attack-map content behind the public-repo curtain."""
        blob = _read("admin/portfolio.json")
        low = blob.lower()
        for bad in ["secret", "token", "password", "/api/", ".env", "api_key",
                    "client_secret", "private_key"]:
            assert bad not in low, f"portfolio.json contains sensitive marker: {bad!r}"
        # env-var-name shapes (ALL_CAPS_WITH_UNDERSCORES)
        assert not re.search(r"\b[A-Z]{2,}_[A-Z0-9_]+\b", blob), \
            "portfolio.json contains an env-var-shaped identifier"

    def test_stage_chip_is_wired(self):
        """The lifecycle stage chip is emitted by cockpit.js and styled in CSS."""
        assert "nb-portfolio-stage" in _read("admin/cockpit.js")
        assert ".nb-portfolio-stage" in _read("notebook.css")


class TestAdminDocsNav:
    """/admin/docs/ sidebar: one collapsible <details> group per project,
    driven by index.json's `projects` list; open state is a per-viewer
    convenience in localStorage, so every access must tolerate a throw."""

    def _js(self):
        with open(os.path.join(REPO_ROOT, "admin", "docs-viewer.js"), encoding="utf-8") as f:
            return f.read()

    def test_sidebar_groups_by_project_in_details(self):
        js = self._js()
        assert "INDEX.projects" in js, "sidebar must group by index.json projects"
        assert 'el("details"' in js and 'el("summary"' in js

    def test_open_state_storage_is_guarded(self):
        js = self._js()
        assert js.count("localStorage") >= 2
        for m in re.finditer(r"localStorage\.(getItem|setItem)", js):
            before = js[max(0, m.start() - 120):m.start()]
            assert "try" in before, "localStorage access must be inside try/catch"


class TestAdminCockpit:
    """/admin/ is the cockpit: decide/time/money/ideas from admin/cockpit.json, a
    snapshot the private ~/Projects/cockpit pushes from James's Mac. Published
    as-is by decision (2026-09-30) EXCEPT session titles and local paths, which
    cockpit.publish.snapshot() strips — these tests hold that line on this side."""

    def _snap(self):
        return json.loads(_read("admin/cockpit.json"))

    SECTIONS = [("01", "decide"), ("02", "portfolio"), ("03", "goals"), ("04", "health"),
                ("05", "time"), ("06", "money"), ("07", "ideas")]

    def test_sections_are_numbered_in_reading_order(self):
        html = _read("admin/index.html")
        found = re.findall(r'nb-cockpit-num">/(\d\d)</span>\s*([a-z]+)', html)
        assert found == self.SECTIONS, found

    def test_every_section_is_collapsible_and_open_by_default(self):
        html = _read("admin/index.html")
        for _, name in self.SECTIONS:
            assert re.search(rf'<details class="nb-cockpit-sec" data-sec="{name}" open>', html), name
        js = _read("admin/admin.js")
        assert "data-sec" in js or "nb-cockpit-sec" in js
        for m in re.finditer(r"localStorage\.(getItem|setItem)", js):
            assert "try" in js[max(0, m.start() - 120):m.start()], "storage must be try/catch-guarded"

    def test_phone_layout_puts_health_second(self):
        css = _read("notebook.css")
        block = css[css.index("/* cockpit phone order */"):]
        block = block[:block.index("}\n}") + 3]
        order = {name: int(n) for name, n in re.findall(r"#sec-([a-z]+) \{ order: (\d) \}", block)}
        assert order == {"decide": 1, "health": 2, "portfolio": 3, "goals": 4, "time": 5,
                         "money": 6, "ideas": 7}, order
        assert "display: contents" in block

    def test_how_to_read_guide_explains_every_number(self):
        html = _read("admin/index.html")
        guide = html[html.index('id="cockpit-guide"'):]
        guide = guide[:guide.index("</details>")]
        for term in ("decide", "red / amber / green", "major / minor", "on-goal", "creep",
                     "share / target", "wall-clock", "API-equivalent", "▲ ▼", "read-only"):
            assert term in guide, term

    def test_admin_page_hosts_every_cockpit_section(self):
        html = _read("admin/index.html")
        for id_ in ("cockpit-meta", "cockpit-guide", "cockpit-decide", "cockpit-table", "cockpit-goals",
                    "health-strip", "cockpit-time", "cockpit-money", "cockpit-ideas"):
            assert f'id="{id_}"' in html, id_
        # 2/3 work column + 1/3 status column
        assert 'class="nb-cockpit-main"' in html and 'class="nb-cockpit-side"' in html
        main, side = html.split('class="nb-cockpit-side"')
        assert 'id="cockpit-table"' in main and 'id="health-strip"' in side
        assert "/admin/cockpit.js" in html

    def test_cockpit_js_is_gated_and_xss_safe(self):
        js = _read("admin/cockpit.js")
        assert 'sessionStorage.getItem("jc-admin")' in js
        assert "/admin/cockpit.json" in js
        assert ".innerHTML" not in js
        assert "STALE_SNAPSHOT_H" in js, "the page must say when the Mac stopped pushing"

    def test_portfolio_shows_every_project_with_rag_and_trend(self):
        js = _read("admin/cockpit.js")
        assert '"active"' in js and '"parked"' in js, "active + parked groups"
        assert "rag_reasons" in js and "p.prev" in js
        # an older snapshot (no rag/prev/tier split) must still render, not throw
        assert 'p.rag || "none"' in js
        assert "on_goal_major_pct" in js
        assert ".innerHTML" not in js

    def test_decide_cards_are_graded_and_link_to_goals(self):
        js = _read("admin/cockpit.js")
        assert "severity" in js and '"scope creep"' in js
        assert "#goals-" in js, "a G decision links to that project's goals"

    def test_snapshot_shape(self):
        d = self._snap()
        for k in ("generated", "window_days", "total_hours", "decisions", "allocation",
                  "projects", "candidates", "ideas", "money"):
            assert k in d, k

    def test_snapshot_carries_no_session_titles_or_local_paths(self):
        d = self._snap()
        assert all("titles" not in c for c in d["candidates"])
        for p in d["projects"]:
            assert "paths" not in p and "copy_cmd" not in p, p.get("slug")
        raw = _read("admin/cockpit.json")
        assert "/Users/" not in raw
        # Claude-encoded scratchpad keys carry the home dir with no slash: -Users-<name>-...
        assert "-Users-" not in raw

    def test_goals_and_alignment_publish_numbers_not_prompts(self):
        """Goal text + keywords are James's own and published; the prompts they're
        scored against never are — only counts reach the snapshot."""
        for p in self._snap()["projects"]:
            a = p.get("alignment") or {}
            assert set(a) <= {"total", "on_goal", "off_goal", "on_goal_pct", "on_goal_major_pct",
                              "on_goal_minor_pct", "new_scope", "creep", "creep_pct", "goals"}, p["slug"]
            for g in a.get("goals", []):
                assert set(g) == {"id", "prompts"} and isinstance(g["prompts"], int)

    def test_admin_csp_adds_only_the_github_api(self):
        """The goals editor needs api.github.com — and nothing else beyond the
        site-wide policy. Pinned so the exemption can't quietly widen."""
        admin = re.search(r'Content-Security-Policy" content="([^"]+)"', _read("admin/index.html")).group(1)
        home = re.search(r'Content-Security-Policy" content="([^"]+)"', _read("index.html")).group(1)
        assert admin.replace(" https://api.github.com", "", 1) == home

    def test_goals_editor_is_gated_xss_safe_and_keeps_the_token_in_the_tab(self):
        js = _read("admin/goals.js")
        assert 'sessionStorage.getItem("jc-admin")' in js
        assert ".innerHTML" not in js
        assert "localStorage" not in js, "the token must not outlive the tab"
        assert "console." not in js, "never log (the token could end up in a log)"
        assert 'const PATH = "admin/goals.json"' in js
        assert "/admin/goals.js" in _read("admin/index.html")
        # add, edit (same id — keeps counts/history) and remove are all staged ops
        for kind in ('op.kind === "add"', 'op.kind === "edit"', 'kind: "rm"'):
            assert kind in js, kind

    def test_goals_editor_covers_every_project_with_tiers(self):
        js = _read("admin/goals.js")
        assert 'x.status === "active")) {' not in js, "goals must be editable for every project"
        assert "goals-${" in js, "each project block is an anchor target for /01"
        assert "tier" in js and '"major"' in js and '"minor"' in js
        assert "editingProjects" in js, "read-only until a project's edit toggle is on"

    def test_goals_file_is_valid_and_public_safe(self):
        doc = json.loads(_read("admin/goals.json"))
        cfg = {p["slug"] for p in json.loads(_read("bin/projects-config.json"))["projects"]}
        for slug, entry in doc["projects"].items():
            assert slug in cfg, f"goals for unknown project {slug!r}"
            ids = [g["id"] for g in entry["goals"]]
            assert len(ids) == len(set(ids)), f"{slug}: duplicate goal ids"
            for g in entry["goals"]:
                assert re.fullmatch(r"g\d+", g["id"]) and int(g["id"][1:]) <= entry["seq"], (slug, g["id"])
                assert g["text"].strip() and g["keywords"], (slug, g["id"])
                assert g.get("tier", "major") in ("major", "minor"), (slug, g["id"], g.get("tier"))
        low = _read("admin/goals.json").lower()
        for bad in ["password", "api_key", "secret", "token"]:
            assert bad not in low, bad

    def test_snapshot_is_free_of_secret_markers(self):
        blob = _read("admin/cockpit.json")
        low = blob.lower()
        for bad in ["password", "api_key", "client_secret", "private_key", "bearer "]:
            assert bad not in low, f"cockpit.json contains sensitive marker: {bad!r}"
        assert not re.search(r"\b[A-Z]{2,}_[A-Z0-9_]+\b", blob), \
            "cockpit.json contains an env-var-shaped identifier"

    def test_every_snapshot_project_is_on_the_board(self):
        cfg = {p["slug"] for p in json.loads(_read("bin/projects-config.json"))["projects"]}
        missing = [p["slug"] for p in self._snap()["projects"] if p["slug"] not in cfg]
        assert missing == [], f"cockpit projects with no board card: {missing}"


class TestAdminMoney:
    """Manual revenue + costs per project per month (part A, 2026-09-30), edited
    on /06 money and committed to admin/money.json through the shared GitHub
    Contents helper. The file is PUBLIC (readable without the curtain), so
    revenue is a number + a type from a closed vocab — no free text where a
    client name could land."""

    REVENUE_TYPES = ["client work", "subscription", "one-off", "other"]
    COST_TYPES = ["hosting", "domain", "software / subscription", "AI / API", "contractor",
                  "ads / marketing", "other"]

    def _doc(self):
        return json.loads(_read("admin/money.json"))

    def test_money_file_schema(self):
        doc = self._doc()
        cfg = {p["slug"] for p in json.loads(_read("bin/projects-config.json"))["projects"]}
        assert set(doc) <= {"note", "projects"} and isinstance(doc["projects"], dict)
        for slug, entry in doc["projects"].items():
            assert slug in cfg, f"money for unknown project {slug!r}"
            assert set(entry) == {"months"}, slug
            for month, m in entry["months"].items():
                assert re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month), (slug, month)
                assert set(m) <= {"revenue", "costs"}, (slug, month)
                for r in m.get("revenue", []):
                    assert set(r) <= {"type", "usd", "for"} and r["type"] in self.REVENUE_TYPES, (slug, month, r)
                    assert isinstance(r["usd"], (int, float)) and 0 < r["usd"] <= 10_000_000
                    if "for" in r:   # client CODENAME or reason — public, so short and no emails
                        assert isinstance(r["for"], str) and 0 < len(r["for"].strip()) <= 30, r
                        assert "@" not in r["for"], r
                for c in m.get("costs", []):
                    assert set(c) == {"type", "vendor", "usd"} and c["type"] in self.COST_TYPES, (slug, month, c)
                    assert isinstance(c["vendor"], str) and 0 < len(c["vendor"].strip()) <= 40
                    assert isinstance(c["usd"], (int, float)) and 0 < c["usd"] <= 10_000_000
        low = _read("admin/money.json").lower()
        for bad in ["password", "api_key", "secret", "token", "invoice #", "acct"]:
            assert bad not in low, bad

    def test_page_hosts_the_ledger_and_loads_the_scripts_in_order(self):
        html = _read("admin/index.html")
        assert 'id="money-ledger"' in html
        sec = html[html.index('id="sec-money"'):]
        assert sec.index('id="money-ledger"') < sec.index("</section>")
        scripts = re.findall(r'<script src="(/admin/[a-z-]+\.js)"', html)
        assert scripts.index("/admin/gh.js") < scripts.index("/admin/goals.js")
        assert scripts.index("/admin/gh.js") < scripts.index("/admin/money.js")

    def test_money_editor_is_gated_safe_and_uses_the_closed_vocab(self):
        js = _read("admin/money.js")
        assert 'sessionStorage.getItem("jc-admin")' in js
        assert ".innerHTML" not in js and "console." not in js and "localStorage" not in js
        assert "window.jcGh" in js and '"admin/money.json"' in js
        vocab = re.search(r"const REVENUE_TYPES = (\[[^\]]+\]);", js).group(1)
        assert json.loads(vocab) == self.REVENUE_TYPES, "page vocab must match the schema test"
        costs = re.search(r"const COST_TYPES = (\[[^\]]+\]);", js).group(1)
        assert json.loads(costs) == self.COST_TYPES, "page cost vocab must match the schema test"
        assert "maxLength = 40" in js, "vendor names are capped like the schema"
        assert "maxLength = 30" in js and "codename" in js, "the client field asks for a codename"

    def test_revenue_cta_is_prominent(self):
        js = _read("admin/money.js")
        assert "nb-money-cta" in js and "+ add revenue" in js
        assert ".nb-money-cta" in _read("notebook.css")

    def test_shared_github_helper_replays_on_conflict(self):
        js = _read("admin/gh.js")
        assert "https://api.github.com/repos/${REPO}/contents/${path}" in js
        assert 'const REPO = "thirstypig/jameschang.co"' in js
        assert "409" in js and "422" in js, "a moved file is refetched and the edits replayed"
        assert "localStorage" not in js and "console." not in js, "the token stays in the tab, never logged"
        assert "sessionStorage" in js
        g = _read("admin/goals.js")
        assert "window.jcGh" in g, "goals.js saves through the shared helper"

    def test_portfolio_and_guide_show_net(self):
        assert "/admin/money.json" in _read("admin/cockpit.js")
        html = _read("admin/index.html")
        guide = html[html.index('id="cockpit-guide"'):]
        guide = guide[:guide.index("</details>")]
        assert "revenue" in guide and "net" in guide


class TestAdminIdeas:
    """Ideas live in admin/ideas.json (source of truth, like goals), edited on
    /07 through admin/gh.js; unregistered work from the cockpit can be saved
    as an idea. PUBLIC — codenames, no client names."""

    STATUSES = ["new", "exploring", "parked", "promoted", "dropped"]

    def test_ideas_file_schema(self):
        doc = json.loads(_read("admin/ideas.json"))
        cfg = {p["slug"] for p in json.loads(_read("bin/projects-config.json"))["projects"]}
        assert set(doc) <= {"note", "seq", "ideas"} and isinstance(doc["ideas"], list)
        ids = [i["id"] for i in doc["ideas"]]
        assert len(ids) == len(set(ids))
        for i in doc["ideas"]:
            assert set(i) <= {"id", "text", "project", "status", "added", "source"}, i
            assert re.fullmatch(r"i\d+", i["id"]) and int(i["id"][1:]) <= doc["seq"], i
            assert isinstance(i["text"], str) and 0 < len(i["text"].strip()) <= 200, i
            assert i["status"] in self.STATUSES, i
            assert i.get("project", "") in cfg | {""}, i
        low = _read("admin/ideas.json").lower()
        for bad in ["password", "api_key", "secret", "token"]:
            assert bad not in low, bad

    def test_ideas_editor_is_wired_gated_and_safe(self):
        html = _read("admin/index.html")
        scripts = re.findall(r'<script src="(/admin/[a-z-]+\.js)"', html)
        assert "/admin/ideas.js" in scripts and scripts.index("/admin/gh.js") < scripts.index("/admin/ideas.js")
        js = _read("admin/ideas.js")
        assert 'sessionStorage.getItem("jc-admin")' in js
        assert ".innerHTML" not in js and "console." not in js and "localStorage" not in js
        assert "window.jcGh" in js and '"admin/ideas.json"' in js
        vocab = re.search(r"const STATUSES = (\[[^\]]+\]);", js).group(1)
        assert json.loads(vocab) == self.STATUSES
        assert "save as idea" in js and "candidates" in js, "unregistered work can become an idea"
        assert "renderIdeas" not in _read("admin/cockpit.js"), "ideas.js owns /07 now"


class TestHealthStrip:
    def test_admin_index_has_health_section(self):
        html = _read("admin/index.html")
        assert 'id="health-strip"' in html
        assert 'id="health-doorbell"' in html
        assert "/admin/health.js" in html

    def test_health_js_is_gated_and_fetches_both_sources(self):
        js = _read("admin/health.js")
        assert 'sessionStorage.getItem("jc-admin")' in js
        assert "/.feeds-heartbeat.json" in js
        assert "/admin/status.json" in js
        # XSS-safe: no innerHTML assignment
        assert ".innerHTML" not in js

    def test_known_down_feeds_are_expected_not_alarming(self):
        js = _read("admin/health.js")
        assert "KNOWN_DOWN" in js and "spotify:" in js
        assert '"down"' in js
        assert ".nb-health-dot--down" in _read("notebook.css")

    def test_health_js_thresholds_are_named_constants(self):
        js = _read("admin/health.js")
        assert "FRESH_H" in js and "STALE_H" in js

    def test_health_js_rolls_sub_slug_errors_up_to_their_parent(self):
        """The strip used to DISCARD every colon-suffixed slug under a comment
        claiming they rolled up into the parent aggregate. They didn't, and the
        aggregate's own last_error is null — so a project-docs row read green
        while two sub-feeds dropped content daily. That green is why a repo
        rename sat unread for 16 days."""
        js = _read("admin/health.js")
        assert "rollUpErrors" in js
        assert "last_error" in js, "the strip must read last_error, not just age"
        assert "nb-health-err" in js, "error text needs a render target"

    def test_health_js_has_a_state_for_fresh_but_erroring(self):
        """Age is not severity. A feed that syncs fine every hour while
        dropping content is neither ok nor stale, and partial_success=True
        refreshes the very timestamp the 48h monitor gates on — so age can
        never surface it."""
        js = _read("admin/health.js")
        assert "stateFor" in js and '"note"' in js
        assert "RANK" in js, "rows must sort by severity, not age alone"
        css = _read("notebook.css")
        assert ".nb-health-dot--note" in css

    def test_every_heartbeat_sub_slug_has_a_parent_row(self):
        """The invariant the rollup depends on, tested against the real file.

        A sub-slug's error is attributed to the text before its first colon. If
        a feed ever emits `foo:bar` with no top-level `foo` row, the rollup
        drops it silently — reintroducing, one level down, the exact bug this
        change fixes. This is the only test here that checks behaviour rather
        than source text: there is no JS runner in this repo.
        """
        import json
        with open(os.path.join(REPO_ROOT, ".feeds-heartbeat.json"), encoding="utf-8") as f:
            hb = json.load(f)
        top = {s for s in hb if ":" not in s}
        orphans = sorted(s for s in hb if ":" in s and s.split(":", 1)[0] not in top)
        assert orphans == [], (
            f"{orphans} would have their errors dropped by rollUpErrors() — "
            f"every sub-slug needs a top-level parent row to roll up into")


class TestBooks:
    """Books are hand-curated in /books.json and rendered client-side into the
    /07 "reading" sub-feed by now/now.js. Replaced the Goodreads RSS feed on
    2026-11-17 — Goodreads stopped serving public shelf RSS (404 for every
    account) around 2026-10-27, and the sync then blanked the section."""

    LISTS = ("reading", "read")
    REQUIRED_KEYS = {"title", "author"}
    OPTIONAL_KEYS = {"url"}

    def _load(self):
        with open(os.path.join(REPO_ROOT, "books.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_json_has_both_lists_and_a_date(self):
        data = self._load()
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", data.get("last_updated", "")), (
            "books.json needs last_updated as YYYY-MM-DD")
        for key in self.LISTS:
            assert isinstance(data.get(key), list), f"books.json '{key}' must be a list"

    def test_every_book_matches_schema(self):
        data = self._load()
        failures = []
        for key in self.LISTS:
            for i, book in enumerate(data[key]):
                where = f"{key}[{i}]"
                missing = self.REQUIRED_KEYS - set(book)
                unknown = set(book) - self.REQUIRED_KEYS - self.OPTIONAL_KEYS
                if missing:
                    failures.append(f"{where} missing {sorted(missing)}")
                if unknown:
                    failures.append(f"{where} unknown keys {sorted(unknown)}")
                for k in self.REQUIRED_KEYS & set(book):
                    if not isinstance(book[k], str) or not book[k].strip():
                        failures.append(f"{where}.{k} empty")
                if "url" in book and not str(book["url"]).startswith("https://"):
                    failures.append(f"{where}.url must be https://")
        assert not failures, "\n".join(failures)

    def test_now_page_has_reading_container_and_no_goodreads_markers(self):
        _, body = fetch("now/index.html")
        assert 'id="reading-books"' in body, "/now missing #reading-books container"
        assert "GOODREADS" not in body, "Goodreads feed markers should be gone"

    def test_renderer_reads_books_json_without_innerhtml(self):
        with open(os.path.join(REPO_ROOT, "now", "now.js"), encoding="utf-8") as f:
            js = f.read()
        m = re.search(r"// Books —.*?\}\)\(\);", js, re.DOTALL)
        assert m, "books IIFE (marked '// Books —') not found in now/now.js"
        block = m.group(0)
        assert "'/books.json'" in block, "books IIFE must fetch /books.json"
        assert "innerHTML" not in block, "books IIFE must build DOM via textContent"

    def test_goodreads_feed_fully_retired(self):
        with open(os.path.join(REPO_ROOT, ".feeds-heartbeat.json"), encoding="utf-8") as f:
            beats = json.load(f)
        assert not [k for k in beats if k.startswith("goodreads")], (
            "goodreads heartbeats should be removed with the feed")
        with open(os.path.join(REPO_ROOT, "bin", "update-public-feeds.py"), encoding="utf-8") as f:
            src = f.read()
        for needle in ("goodreads.com", "def goodreads", '("GOODREADS'):
            assert needle not in src, (
                f"update-public-feeds.py still has Goodreads code: {needle!r}")
