#!/usr/bin/env python3
"""Fetch latest WHOOP data and update /now/index.html.

Called by the GitHub Action on a daily cron. Uses an encrypted refresh token
file (.whoop-token.enc) that gets re-encrypted after each token rotation.
"""

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from _shared import (
    escape_html,
    replace_marker,
    record_heartbeat,
    require_env,
    sanitize_error,
    content_changed,
    format_update_time,
    read_now_html,
    write_now_html,
    NOW_HTML,
    USER_AGENT,
    REPO_ROOT,
)

API_BASE = "https://api.prod.whoop.com/developer/v2"
TOKEN_ENC = os.path.join(REPO_ROOT, ".whoop-token.enc")


def decrypt_refresh_token():
    """Decrypt the refresh token from .whoop-token.enc using WHOOP_TOKEN_KEY."""
    if not os.path.exists(TOKEN_ENC):
        print(f"ERROR: {TOKEN_ENC} not found. Run bin/whoop-encrypt.sh first.", file=sys.stderr)
        sys.exit(1)
    # Pass the key via env: form so it's never visible in /proc/<pid>/cmdline.
    result = subprocess.run(
        ["openssl", "enc", "-aes-256-cbc", "-d", "-pbkdf2", "-iter", "600000",
         "-in", TOKEN_ENC, "-pass", "env:WHOOP_TOKEN_KEY"],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        print(f"Decryption failed: {result.stderr}", file=sys.stderr)
        sys.exit(1)
    return result.stdout.strip()


def encrypt_refresh_token(token):
    """Encrypt the refresh token to .whoop-token.enc."""
    result = subprocess.run(
        ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "600000",
         "-out", TOKEN_ENC, "-pass", "env:WHOOP_TOKEN_KEY"],
        input=token, capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        print(f"Encryption failed: {result.stderr}", file=sys.stderr)
        sys.exit(1)


def get_access_token():
    """Exchange refresh token for a fresh access token."""
    client_id = os.environ["WHOOP_CLIENT_ID"]
    client_secret = os.environ["WHOOP_CLIENT_SECRET"]
    refresh_token = decrypt_refresh_token()

    data = urlencode({
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": "https://jameschang.co/whoop/callback/",
        "scope": "read:recovery read:sleep read:workout read:cycles read:profile read:body_measurement offline",
    }).encode()

    req = Request(
        "https://api.prod.whoop.com/oauth/oauth2/token",
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )

    try:
        with urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read())
    except HTTPError as e:
        print(f"Token refresh failed: {sanitize_error(e)}", file=sys.stderr)
        sys.exit(1)

    new_refresh = body.get("refresh_token")
    return body["access_token"], new_refresh


# Set True whenever a data-endpoint call returns an HTTP error (e.g. a 403 from a
# revoked/insufficient scope; token refresh still succeeds, so it isn't caught
# upstream). Lets main() tell "WHOOP said no" apart from "no data today" so a
# broken feed doesn't keep refreshing its health heartbeat — see main().
_api_error = False


def api_get(token, path, params=None):
    """GET request to WHOOP API."""
    url = f"{API_BASE}{path}"
    if params:
        url += "?" + urlencode(params)
    req = Request(url, headers={
        "Authorization": f"Bearer {token}",
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    })
    try:
        with urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())
    except HTTPError as e:
        global _api_error
        _api_error = True
        print(f"API {path} failed: {sanitize_error(e)}", file=sys.stderr)
        return {"records": []}


def fetch_latest_recovery(token):
    data = api_get(token, "/recovery", {"limit": "1"})
    records = data.get("records", [])
    if not records:
        return None
    score = records[0].get("score", {})
    return {
        "recovery_score": score.get("recovery_score"),
        "hrv": score.get("hrv_rmssd_milli"),
        "resting_hr": score.get("resting_heart_rate"),
    }


def fetch_latest_sleep(token):
    # Pull several records and skip naps. WHOOP logs naps as separate sleep
    # activities, so limit=1 can land on a 30-min daytime nap instead of the
    # main nightly sleep the app headlines. `nap` is a top-level boolean on
    # each sleep record (sibling of `score`). Pick the most recent NON-nap by
    # `end` timestamp rather than trusting the API's default sort order.
    data = api_get(token, "/activity/sleep", {"limit": "10"})
    records = data.get("records", [])
    main_sleeps = [r for r in records if not r.get("nap", False)]
    if not main_sleeps:
        return None
    record = max(main_sleeps, key=lambda r: r.get("end") or r.get("start") or "")
    score = record.get("score", {}) or {}
    stages = score.get("stage_summary", {}) or {}
    # Actual sleep time = in-bed minus awake (matches what the WHOOP app displays)
    in_bed_ms = stages.get("total_in_bed_time_milli", 0)
    awake_ms = stages.get("total_awake_time_milli", 0)
    slept_ms = max(in_bed_ms - awake_ms, 0)
    hours = slept_ms // 3_600_000
    minutes = (slept_ms % 3_600_000) // 60_000
    return {
        "hours": hours,
        "minutes": minutes,
        "efficiency": score.get("sleep_efficiency_percentage"),
    }


def fetch_latest_cycle(token):
    data = api_get(token, "/cycle", {"limit": "1"})
    records = data.get("records", [])
    if not records:
        return None
    score = records[0].get("score", {})
    return {
        "day_strain": score.get("strain"),
    }


def recovery_color(score):
    """Maps a WHOOP recovery score (0-100) to a notebook .v color class.

    pos = WHOOP green (>= 67), warn = WHOOP yellow (34-66),
    danger = WHOOP red (< 34), muted = no data.
    """
    if score is None:
        return "muted"
    if score >= 67:
        return "pos"
    if score >= 34:
        return "warn"
    return "danger"


def _stat(key, value, color_class=""):
    """Render one .nb-stat tile."""
    v_class = f"v {escape_html(color_class)}".strip() if color_class else "v"
    return (
        '        <div class="nb-stat">\n'
        f'          <div class="k">{escape_html(key)}</div>\n'
        f'          <div class="{v_class}">{value}</div>\n'
        '        </div>'
    )


def build_html(recovery, sleep, cycle):
    """Emits a 4-tile nb-grid-4 (recovery, hrv, resting hr, sleep) plus an
    update-line that surfaces day-strain when available. The hand-crafted
    notebook /now placeholder used the same shape \u2014 preserving it here means
    every cron sync round-trips with no visual regression."""
    now = escape_html(format_update_time())
    tiles = []

    # Recovery \u2014 colored by WHOOP zone
    if recovery and recovery.get("recovery_score") is not None:
        score = recovery["recovery_score"]
        color = recovery_color(score)
        tiles.append(_stat("recovery", escape_html(f"{score:.0f}%"), color))
    else:
        tiles.append(_stat("recovery", "\u2014", "muted"))

    # HRV
    hrv_val = "\u2014"
    if recovery and recovery.get("hrv") is not None:
        hrv_val = escape_html(f'{recovery["hrv"]:.0f} ms')
    tiles.append(_stat("hrv", hrv_val))

    # Resting HR
    rhr_val = "\u2014"
    if recovery and recovery.get("resting_hr") is not None:
        rhr_val = escape_html(f'{recovery["resting_hr"]:.0f} bpm')
    tiles.append(_stat("resting hr", rhr_val))

    # Sleep
    if sleep:
        h, m = sleep["hours"], sleep["minutes"]
        sleep_val = escape_html(f"{h}h {m:02d}m")
    else:
        sleep_val = "\u2014"
    tiles.append(_stat("sleep", sleep_val))

    parts = ['      <div class="nb-grid-4">'] + tiles + ['      </div>']

    # Day strain + update timestamp on a single trailing line
    strain_suffix = ""
    if cycle and cycle.get("day_strain") is not None:
        strain_suffix = f' &middot; day strain {escape_html(f"{cycle["day_strain"]:.1f}")}'
    sleep_eff_suffix = ""
    if sleep and sleep.get("efficiency") is not None:
        sleep_eff_suffix = f' &middot; sleep efficiency {escape_html(f"{sleep["efficiency"]:.0f}%")}'
    parts.append(
        f'      <p class="feed-updated">Auto-updated {now} via <a href="https://www.whoop.com">WHOOP</a> API'
        f'{strain_suffix}{sleep_eff_suffix}</p>'
    )

    return "\n".join(parts)


# --- Private health dashboard feed -------------------------------------------
# Sends the last few nights to health.jameschang.co, which files them in Notion.
# Lives in this script on purpose: WHOOP rotates the refresh token on every use,
# so a second app with its own copy of the token would break this feed.
# This repo's Action logs are PUBLIC: never print health values here.

def _whoop_records(token, path, start_iso):
    """All records since start_iso. Raises on any error so the caller can skip."""
    records, next_token = [], None
    while True:
        params = {"limit": "25", "start": start_iso}
        if next_token:
            params["nextToken"] = next_token
        req = Request(f"{API_BASE}{path}?{urlencode(params)}", headers={
            "Authorization": f"Bearer {token}", "User-Agent": USER_AGENT, "Accept": "application/json",
        })
        with urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read())
        records += body.get("records", [])
        next_token = body.get("next_token")
        if not next_token:
            return records


def _local_date(iso_utc, offset):
    """WHOOP gives UTC times plus an offset like '-08:00'. Return the local date."""
    sign = -1 if offset.startswith("-") else 1
    digits = offset.lstrip("+-").split(":") if offset not in ("", "Z") else ["0", "0"]
    delta = timedelta(hours=int(digits[0]), minutes=int(digits[1])) * sign
    return (datetime.fromisoformat(iso_utc.replace("Z", "+00:00")) + delta).date().isoformat()


def build_dashboard_days(sleeps, recoveries, cycles):
    """One dict per day, dated by the morning you woke up."""
    main = {}
    for s in sleeps:
        if s.get("nap") or s.get("score_state") != "SCORED" or not s.get("end"):
            continue
        day = _local_date(s["end"], s.get("timezone_offset", ""))
        stages = s["score"]["stage_summary"]
        ms = max(stages["total_in_bed_time_milli"] - stages["total_awake_time_milli"], 0)
        if day not in main or ms > main[day][1]:
            main[day] = (s, ms)
    by_sleep = {r.get("sleep_id"): r["score"] for r in recoveries if r.get("score_state") == "SCORED"}
    cycle_by_id = {r.get("sleep_id"): r.get("cycle_id") for r in recoveries}
    # An open cycle's strain is still climbing, so only finished days are sent.
    strain = {c["id"]: c["score"]["strain"] for c in cycles if c.get("end") and c.get("score_state") == "SCORED"}
    days = []
    for day, (s, ms) in sorted(main.items()):
        rec = by_sleep.get(s["id"], {})
        row = {
            "date": day, "sleep_hours": round(ms / 3_600_000, 2),
            "sleep_efficiency": s["score"].get("sleep_efficiency_percentage"),
            "recovery": rec.get("recovery_score"), "hrv_ms": rec.get("hrv_rmssd_milli"),
            "resting_hr": rec.get("resting_heart_rate"), "strain": strain.get(cycle_by_id.get(s["id"])),
        }
        days.append({k: v for k, v in row.items() if v is not None})
    return days


def push_private_dashboard(token):
    """Best effort: a problem here must never break the public /now feed."""
    url, key = os.environ.get("HEALTH_INGEST_URL"), os.environ.get("HEALTH_INGEST_TOKEN")
    if not url or not key:
        return
    try:
        back = int(os.environ.get("HEALTH_BACKFILL_DAYS") or 7)
        start = (datetime.now(timezone.utc) - timedelta(days=back)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        days = build_dashboard_days(
            _whoop_records(token, "/activity/sleep", start),
            _whoop_records(token, "/recovery", start),
            _whoop_records(token, "/cycle", start),
        )
        for i in range(0, len(days), 20):
            req = Request(url, method="POST",
                          data=json.dumps({"source": "WHOOP", "days": days[i:i + 20]}).encode(),
                          headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                   "User-Agent": USER_AGENT})
            with urlopen(req, timeout=120) as resp:  # a sleeping free server needs about a minute
                resp.read()
        print(f"Private dashboard: sent {len(days)} day(s).")
    except Exception as e:  # noqa: BLE001
        print(f"Private dashboard: skipped ({type(e).__name__}).", file=sys.stderr)


def main():
    require_env("WHOOP_TOKEN_KEY", "WHOOP_CLIENT_ID", "WHOOP_CLIENT_SECRET")

    access_token, new_refresh = get_access_token()

    # Encrypt the rotated refresh token IMMEDIATELY (matching update-trakt.py).
    # WHOOP rotates refresh tokens on every use, so the old one is dead
    # the moment get_access_token() returns. If we delayed this to post-write
    # and the runner died (or write_now_html raised), the new token would be
    # lost and the committed .whoop-token.enc would still hold the now-invalid
    # old token → permanent break until manual ./bin/whoop-auth.sh re-run.
    if new_refresh:
        encrypt_refresh_token(new_refresh)
        print("Refresh token rotated and re-encrypted.")

    push_private_dashboard(access_token)

    recovery = fetch_latest_recovery(access_token)
    sleep = fetch_latest_sleep(access_token)
    cycle = fetch_latest_cycle(access_token)

    if _api_error:
        # A data endpoint returned an HTTP error (commonly a 403 after a scope was
        # revoked). Leave /now untouched and DON'T record a heartbeat: a transient
        # error self-heals next run, while a persistent one lets the staleness
        # monitor open a single issue after 48h instead of the feed silently
        # rendering em-dash placeholders. The rotated refresh token was already
        # re-encrypted above, so returning here doesn't lose it.
        print(
            "WHOOP API error — leaving /now unchanged and skipping the heartbeat "
            "so the staleness monitor can flag it. Re-auth with ./bin/whoop-auth.sh.",
            file=sys.stderr,
        )
        return

    html_block = build_html(recovery, sleep, cycle)

    old_content = read_now_html()
    new_content, replaced = replace_marker(old_content, "WHOOP", html_block)
    if not replaced:
        print("ERROR: WHOOP markers not found in now/index.html", file=sys.stderr)
        sys.exit(1)

    if not content_changed(old_content, new_content):
        record_heartbeat("whoop")
        print("No meaningful changes")
        sys.exit(0)

    write_now_html(new_content)
    record_heartbeat("whoop")
    print(f"Updated {NOW_HTML} with latest WHOOP data.")

    if recovery and recovery["recovery_score"] is not None:
        print(f"  Recovery: {recovery['recovery_score']:.0f}%")
    if sleep:
        print(f"  Sleep: {sleep['hours']}h {sleep['minutes']:02d}m")
    if cycle and cycle.get("day_strain") is not None:
        print(f"  Strain: {cycle['day_strain']:.1f}")


if __name__ == "__main__":
    main()
