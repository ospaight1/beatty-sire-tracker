"""CCI Live (cci.auction): uses the site's own sire search, then each matching lot page."""
import html
import json
import re
import urllib.parse

from ..http import fetch

BASE = "https://cci.auction"
SITE = "CCI Live"


def _page_data(text):
    m = re.search(r'data-page="([^"]*)"', text)
    if not m:
        raise RuntimeError("CCI page had no data block (layout changed?)")
    return json.loads(html.unescape(m.group(1)))["props"]


def _detail(items, title):
    for d in items or []:
        if (d.get("title") or "").strip().lower() == title:
            return (d.get("text") or "").strip()
    return ""


def _strip_html(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def crawl(matcher, log):
    found = {}
    for name in matcher.search_terms():
        url = f"{BASE}/sire-search/sheep-goat?" + urllib.parse.urlencode({"sire": name})
        try:
            props = _page_data(fetch(url))
        except Exception as e:
            log(f"  ! CCI sire search for {name} failed: {e}")
            continue
        lots = ((props.get("sireSearch") or {}).get("upcoming") or {}).get("lots") or []
        for lot in lots:
            found[lot["id"]] = lot
    log(f"  CCI sire search returned {len(found)} upcoming lots")

    results = []
    for lot in found.values():
        status, sire, group, note = matcher.classify(lot.get("sire"))
        if not status:
            continue
        rec = {
            "site": SITE,
            "sale": (lot.get("auction_name") or "").strip(),
            "location": (lot.get("location") or "").strip(),
            "lot": str(lot.get("full_lot_number") or ""),
            "name": (lot.get("name") or "").strip(),
            "sire_listed": (lot.get("sire") or "").strip(),
            "sire": sire, "group": group, "status": status, "note": note,
            "closes": lot.get("starts_at"),
            "url": BASE + lot["url"],
            "sex": "", "dam": "", "consignor": "",
        }
        # The lot page adds sex, dam and consignor, and tells us if it's already closed.
        try:
            p = _page_data(fetch(rec["url"]))
            tl = p.get("timed_lot") or p.get("lot") or {}
            rec["sex"] = _detail(tl.get("epds"), "sex") or _detail(tl.get("details"), "sex")
            rec["dam"] = _detail(tl.get("details"), "dam")
            rec["consignor"] = _strip_html((tl.get("owner") or "").split(":")[0]).rstrip("-– ").strip()
            if tl.get("tag"):
                rec["name"] = rec["name"] or str(tl["tag"])
            lot_state = ((tl.get("state") or {}).get("status") or "").lower()
            sale_state = ((p.get("auction_state") or {}).get("status") or "").lower()
            if lot_state in ("closed", "sold", "passed", "withdrawn") or sale_state == "closed":
                continue
            auction = p.get("auction") or {}
            if auction.get("starts_at"):
                rec["closes"] = auction["starts_at"]
        except Exception as e:
            log(f"  ! CCI lot page {rec['url']} failed: {e}")
        results.append(rec)
    return results
