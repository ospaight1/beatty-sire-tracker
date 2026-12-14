"""SC Online Sales (sconlinesales.com): sheep sale calendar, then each sale's lot list."""
import html
import re
from datetime import datetime, timezone

from ..http import fetch, fetch_json

BASE = "https://www.sconlinesales.com"
SITE = "SC Online Sales"
SHEEP_TAB = 4


def _text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _sales():
    page = fetch(f"{BASE}/Home/GetUpcomingSalesSection?startIndex=1&tabId={SHEEP_TAB}",
                 headers={"X-Requested-With": "XMLHttpRequest"})
    sales = {}
    for m in re.finditer(r'href="/Bids/AuctionsListing/(\d+)"[^>]*>(.*?)</a>', page, flags=re.S):
        sales[m.group(1)] = _text(m.group(2))
    return sales


def _utc(s):
    # SC gives times like "2026-12-16 01:00:00" in UTC.
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).isoformat()
    except Exception:
        return None


def crawl(matcher, log):
    sales = _sales()
    log(f"  SC Online Sales: {len(sales)} sheep sales with catalogs posted")
    results = []
    for sale_id, sale_name in sales.items():
        try:
            lots = fetch_json(f"{BASE}/Lots/Index/{sale_id}",
                              headers={"X-Requested-With": "XMLHttpRequest"})
        except Exception as e:
            log(f"  ! SC sale {sale_id} failed: {e}")
            continue
        location = ""
        m = re.search(r"[-–]\s*([A-Z]{2})\s*$", sale_name)
        if m:
            location = m.group(1)
        for lot in lots or []:
            # Each detail looks like "<strong>Sire: </strong>Bruh", but one entry can hold
            # several labels in a row, so split on every bold label.
            details = {}
            joined = " ".join(lot.get("ItemDetails") or [])
            for k, v in re.findall(r"<strong>\s*([^<:]{1,40}?)\s*:\s*</strong>(.*?)(?=<strong>|$)",
                                   joined, flags=re.S):
                details.setdefault(k.strip().lower(), _text(v))
            sire_text = details.get("sire", "")
            status, sire, group, note = matcher.classify(sire_text)
            if not status:
                continue
            results.append({
                "site": SITE,
                "sale": re.sub(r"\s*[-–]\s*[A-Z]{2}\s*$", "", sale_name).strip(),
                "location": location,
                "lot": (lot.get("LotNumber") or "").lstrip("0") or lot.get("LotNumber") or "",
                "name": (lot.get("LotName") or "").strip(),
                "sire_listed": sire_text,
                "sire": sire, "group": group, "status": status, "note": note,
                "closes": _utc(lot.get("SaleEndsAt") or ""),
                "url": f"{BASE}/Bids/AuctionsListing/{sale_id}",
                "sex": details.get("sex", ""),
                "dam": details.get("dam", ""),
                "consignor": "",
            })
    return results
