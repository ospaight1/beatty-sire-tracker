"""Find upcoming sale lots sired by Beatty's Club Lambs sires and build the web page.

Run from the repository folder:  python -m crawler
"""
import json
import os
import sys
import traceback
from datetime import datetime, timedelta, timezone

from .sires import SireMatcher, guess_sex, load_sires, lot_kind
from .sites import cci, sc, w2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
TEMPLATE = os.path.join(ROOT, "crawler", "page.html")

SITES = [
    ("CCI Live", cci.crawl),
    ("Willoughby Sales", lambda m, log: w2.crawl(m, log, w2.WILLOUGHBY)),
    ("NxtGen Online Sales", lambda m, log: w2.crawl(m, log, w2.NXTGEN)),
    ("SC Online Sales", sc.crawl),
]


def log(msg):
    print(msg, flush=True)


def main():
    started = datetime.now(timezone.utc)
    groups, from_site = load_sires()
    log(f"Beatty sires ({'from beattysclublambs.com' if from_site else 'saved list'}): "
        f"{len(groups['current'])} current, {len(groups['frozen'])} frozen-semen (frozen-semen sires are left out)")
    # Only Beatty's current sires count. Frozen-semen-only sires (Truce, Top Tier, ...) are
    # neither searched for nor matched.
    groups = {"current": groups["current"], "frozen": []}
    matcher = SireMatcher(groups)

    lots, site_status = [], []
    for name, crawl in SITES:
        log(f"Checking {name}...")
        try:
            found = crawl(matcher, log)
            site_status.append({"site": name, "ok": True, "count": len(found)})
            lots.extend(found)
            log(f"  {len(found)} matching lots")
        except Exception as e:
            traceback.print_exc()
            site_status.append({"site": name, "ok": False, "count": 0, "error": str(e)[:200]})
            log(f"  ! {name} failed: {e}")

    now = datetime.now(timezone.utc)
    keep, seen = [], set()
    for r in lots:
        key = (r["url"], r["lot"], r["name"])
        if key in seen:
            continue
        seen.add(key)
        if r.get("closes"):
            try:
                closes = datetime.fromisoformat(r["closes"])
                if closes < now - timedelta(hours=6):
                    continue  # closed more than six hours ago
                if closes > now + timedelta(days=180):
                    # Almost always a typo in the sale's year (e.g. 2031 for 2026). If the same
                    # month and day falls in the next two months, use that date and say so.
                    fixed = None
                    for year in (now.year, now.year + 1):
                        try:
                            guess = closes.replace(year=year)
                        except ValueError:
                            continue
                        if now - timedelta(hours=6) <= guess <= now + timedelta(days=60):
                            fixed = guess
                            break
                    note = (f"The sale site lists the year as {closes.year}." if fixed else
                            f"The sale site lists this closing on {closes:%b %d, %Y}.")
                    r["note"] = (r.get("note") + " " if r.get("note") else "") + note
                    r["closes"] = fixed.isoformat() if fixed else None
            except ValueError:
                r["closes"] = None
        r["kind"] = lot_kind(r.get("name"), r.get("sale"))
        if not r.get("sex"):
            r["sex"] = guess_sex(r.get("name"))
        keep.append(r)
    keep.sort(key=lambda r: (r.get("closes") or "9999", r["sale"], _num(r["lot"])))

    data = {
        "updated": now.isoformat(timespec="seconds"),
        "seconds": round((now - started).total_seconds()),
        "sires": groups,
        "sires_from_site": from_site,
        "sites": site_status,
        "lots": keep,
    }
    os.makedirs(os.path.join(DOCS, "data"), exist_ok=True)
    with open(os.path.join(DOCS, "data", "lots.json"), "w") as f:
        json.dump(data, f, indent=1)
    with open(TEMPLATE) as f:
        page = f.read()
    blob = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    page = page.replace("/*__DATA__*/null", blob)
    with open(os.path.join(DOCS, "index.html"), "w") as f:
        f.write(page)
    log(f"Done: {len(keep)} lots written. Sites: " +
        ", ".join(f"{s['site']} {'ok' if s['ok'] else 'FAILED'}" for s in site_status))
    # Fail the run only if every site failed, so one broken site doesn't blank the page.
    if site_status and not any(s["ok"] for s in site_status):
        sys.exit(1)


def _num(s):
    try:
        return float(str(s).split()[0])
    except Exception:
        return 1e9


if __name__ == "__main__":
    main()
