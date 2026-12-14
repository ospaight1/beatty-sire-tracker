"""Willoughby Sales and NxtGen Online Sales. Both run on the W2 Auctions platform,
so one reader handles both; the platform tells the sites apart by a TenantId header."""
import json
import re

from ..http import fetch_json

API = "https://w2api.w2auctions.com/api/v1/Auctions"

WILLOUGHBY = {"site": "Willoughby Sales", "tenant": "wlivestock.com",
              "web": "https://wlivestock.com"}
NXTGEN = {"site": "NxtGen Online Sales", "tenant": "bid.nxtgensales.com",
          "web": "https://bid.nxtgensales.com"}

# Sales whose names say they're clearly not sheep are skipped, unless they also mention sheep.
NOT_SHEEP = re.compile(r"\b(pigs?|swine|hogs?|barrows?|gilts?|cattle|heifers?|steers?|bulls?|"
                       r"calves|equipment|horses?|equine|puppy|puppies|dogs?|corgi|consignment equipment|"
                       r"rabbits?|poultry|coins?)\b", re.I)
SHEEP = re.compile(r"\b(lambs?|sheep|ewes?|wethers?|rams?|southdowns?|dorsets?|hamps?|suffolks?)\b", re.I)
NOT_SHEEP_SEX = re.compile(r"\b(barrow|gilt|boar|steer|heifer|bull|cow|doe|doeling|buckling|"
                           r"mare|gelding|stallion|filly|colt)\b", re.I)
MONTHS = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"


def _auctions(cfg, status):
    body = {"consignorsKVP": [], "categoriesKVP": [], "filterText": "", "filterStatus": status,
            "filterUnpaidInvoices": False, "filterStatusMinuteOffset": 0,
            "sortField": "[StartDateTime]", "sortDirection": "ASC", "pageNumber": 1,
            "pageSize": 250, "includeUnpublished": False, "includeInactive": False,
            "onlyFavorites": False, "includePrivateSale": False}
    d = fetch_json(f"{API}/GetAuctions", data=body, headers={"TenantId": cfg["tenant"]})
    return d.get("auctions") or []


def clean_sale_name(name):
    """'Alpha Omega Farms I Online Sale I December 15th I VA' -> 'Alpha Omega Farms Online Sale'."""
    parts = [p.strip() for p in re.split(r"\s*//\s*|\s+[I|~]\s+|\s+[-–]\s+", name) if p.strip()]
    keep = []
    for p in parts:
        if re.fullmatch(r"[A-Z]{2}(/[A-Z]{2})?", p):
            continue
        if re.fullmatch(MONTHS + r"\s*\d{1,2}(st|nd|rd|th)?\.?", p, flags=re.I):
            continue
        keep.append(p)
    return " ".join(keep) or name.strip()


def crawl(matcher, log, cfg):
    auctions = {}
    for status in ("open", "future"):
        for a in _auctions(cfg, status):
            auctions[a["auctionId"]] = a
    sales = [a for a in auctions.values()
             if not (NOT_SHEEP.search(a.get("name") or "") and not SHEEP.search(a.get("name") or ""))]
    log(f"  {cfg['site']}: {len(auctions)} open or upcoming sales, {len(sales)} may have sheep")

    results = []
    for a in sales:
        try:
            d = fetch_json(f"{API}/GetAuctionById/{a['auctionId']}", headers={"TenantId": cfg["tenant"]})
            full = (d.get("auctions") or [{}])[0]
        except Exception as e:
            log(f"  ! {cfg['site']} sale {a['auctionId']} failed: {e}")
            continue
        consignors = {c.get("consignorId"): c.get("name") for c in full.get("consignors") or []}
        sale = clean_sale_name(full.get("name") or a.get("name") or "")
        location = ", ".join(x for x in [full.get("city"), full.get("state")] if x)
        for item in full.get("auctionItems") or []:
            if not item.get("active", True) or not item.get("published", True):
                continue
            if (item.get("secondsUntilEnd") or 0) < -6 * 3600:
                continue
            try:
                fields = {f.get("name", "").strip().lower(): (f.get("selectedText") or "").strip()
                          for f in json.loads(item.get("categoryFieldsValues") or "[]")}
            except ValueError:
                fields = {}
            sex = fields.get("sex", "")
            if NOT_SHEEP_SEX.search(sex):
                continue
            sire_text = fields.get("sire", "")
            status, sire, group, note = matcher.classify(sire_text)
            if not status:
                continue
            name = (item.get("name") or "").strip()
            m = re.match(r"\s*lot\s*#?\s*([\w.-]+)", name, flags=re.I)
            dam = fields.get("dam", "")
            dams_sire = fields.get("dam's sire", "")
            if dams_sire and dams_sire.lower() not in dam.lower():
                dam = f"{dam} ({dams_sire})" if dam else f"Dam's sire {dams_sire}"
            results.append({
                "site": cfg["site"],
                "sale": sale,
                "location": location,
                "lot": m.group(1) if m else "",
                "name": fields.get("tag") or name,
                "sire_listed": sire_text,
                "sire": sire, "group": group, "status": status, "note": note,
                "closes": (item.get("endDateTime") or full.get("endDateTime") or "") + "+00:00",
                "url": f"{cfg['web']}/auction/{a['auctionId']}/{item['auctionItemId']}",
                "sex": sex,
                "dam": dam,
                "consignor": consignors.get(item.get("consignorId")) or "",
            })
    return results
