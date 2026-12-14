"""Beatty's Club Lambs sire list, and deciding whether a lot's sire is one of them."""
import html
import re

from .http import fetch

SIRES_URL = "https://beattysclublambs.com/sires/"

# Used if Beatty's website can't be read during a run.
FALLBACK = {
    "current": ["All Rise", "Scooter", "Final Say", "Yahtzee", "Fundido", "Hole In One",
                "Tres Amigos", "Unfiltered", "Bingo", "Bruh", "Under the Radar"],
    "frozen": ["Truce", "Magical", "Strictly Business", "Monkey Business",
               "Temper Tantrum", "Top Tier"],
}

# Other spellings seen in sale catalogs. Keys are normalized sire names.
ALIASES = {
    "tres amigos": ["tres amigo", "3 amigos", "three amigos", "tres amigos s"],
    "hole in one": ["hole in 1", "holeinone"],
    "under the radar": ["under radar"],
    "yahtzee": ["yahtzee"],
}

# A sire field starting with one of these words, but not matching a full name,
# is shown as "needs a look" (e.g. "Tres 3").
DISTINCT_FIRST_WORDS = {"tres": "Tres Amigos", "unfiltered": "Unfiltered",
                        "fundido": "Fundido", "yahtzee": "Yahtzee"}

PREFIXES = ("beattys ", "beatty s ", "beatty ", "bcl s ", "bcl ")


def norm(text):
    t = html.unescape(text or "").lower().replace("&", " and ")
    t = re.sub(r"[’'`]", "", t)
    t = re.sub(r"[^a-z0-9()/ ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def load_sires():
    """Return {"current": [...], "frozen": [...]} read from Beatty's sire page."""
    try:
        page = fetch(SIRES_URL)
    except Exception as e:
        print(f"  ! could not read Beatty sire page ({e}); using saved list")
        return FALLBACK, False
    body = page[page.find("<body"):]
    groups, current_group = {"current": [], "frozen": []}, None
    for m in re.finditer(r"<(h[1-6])[^>]*>(.*?)</\1>", body, flags=re.S):
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        low = text.lower()
        if m.group(1) == "h2":
            if "current sires" in low:
                current_group = "current"
            elif "frozen semen" in low:
                current_group = "frozen"
            else:
                current_group = None
        elif m.group(1) == "h4" and current_group and text:
            name = text.rstrip("!.").strip()
            if name and name not in groups[current_group]:
                groups[current_group].append(name)
    if len(groups["current"]) < 3:  # page layout changed: don't trust it
        print("  ! Beatty sire page looked different than expected; using saved list")
        return FALLBACK, False
    return groups, True


class SireMatcher:
    def __init__(self, groups):
        self.groups = groups
        self.names = {}  # normalized name or alias -> (display name, group)
        for group, names in groups.items():
            for name in names:
                key = norm(name)
                self.names[key] = (name, group)
                for alias in ALIASES.get(key, []):
                    self.names[norm(alias)] = (name, group)
        # longest first so "monkey business" wins over shorter overlaps
        self.keys = sorted(self.names, key=len, reverse=True)

    def all_names(self):
        return [n for g in self.groups.values() for n in g]

    def search_terms(self):
        """Words to type into a site's sire search. Searches match part of a name, so
        "Tres" also finds listings spelled "Tres Amigo" or "Tres 3"."""
        terms = []
        for name in self.all_names():
            key = norm(name)
            first = key.split(" ")[0]
            term = first if first in DISTINCT_FIRST_WORDS else name
            if term not in terms:
                terms.append(term)
            for alias in ALIASES.get(key, []):
                if not any(norm(t) in alias for t in terms):
                    terms.append(alias)
        return terms

    def _strip_prefix(self, t):
        for p in PREFIXES:
            if t.startswith(p):
                return t[len(p):]
        return t

    def _find(self, text):
        for key in self.keys:
            if re.search(r"(^|\s)" + re.escape(key) + r"(\s|$)", text):
                return self.names[key]
        return None

    def classify(self, sire_text):
        """Return (status, sire name, group, note).

        status: "yes"   the lot's sire is a Beatty sire
                "check" probably, but the listing is unclear
                "son"   the sire is a son of a Beatty sire (not counted by default)
                None    not a Beatty sire
        """
        t = norm(sire_text)
        if not t:
            return None, None, None, ""
        primary = t.split("(")[0].strip()
        paren = " ".join(re.findall(r"\(([^)]*)\)", t))
        primary = self._strip_prefix(primary)

        # "Truce son", "Son of Tres Amigos": a different ram
        if re.search(r"(^|\s)(son|grandson)(\s|$)", primary):
            hit = self._find(re.sub(r"(^|\s)(grand)?son( of)?(\s|$)", " ", primary).strip())
            if hit:
                return "son", hit[0], hit[1], f"Sire is {sire_text.strip()}"
        # "Bruh or Wildcat", "Tres Amigos / Unicorn"
        if re.search(r"\s(or)\s|/", primary):
            for part in re.split(r"\s(?:or)\s|/", primary):
                hit = self.names.get(self._strip_prefix(part.strip()))
                if hit:
                    return "check", hit[0], hit[1], f'Sire listed as "{sire_text.strip()}"'
        hit = self.names.get(primary)
        if hit:
            return "yes", hit[0], hit[1], ""
        hit = self._find(primary)
        if hit and " x " not in f" {primary} ":
            return "check", hit[0], hit[1], f'Sire listed as "{sire_text.strip()}"'
        first = primary.split(" ")[0] if primary else ""
        if first in DISTINCT_FIRST_WORDS:
            name = DISTINCT_FIRST_WORDS[first]
            key = norm(name)
            if key in self.names:
                return "check", name, self.names[key][1], f'Sire listed as "{sire_text.strip()}"'
        hit = self._find(paren)
        if hit:
            return "son", hit[0], hit[1], f'Sire is {sire_text.strip()}'
        return None, None, None, ""


SEMEN_RE = re.compile(r"\bsemen\b|\bstraws?\b|\bembryos?\b|\bunits? of\b|\b\d+\s*units?\b|\bpregnanc", re.I)


def lot_kind(lot_name, sale_name=""):
    if SEMEN_RE.search(lot_name or "") or re.search(r"semen sale", sale_name or "", re.I):
        return "semen"
    return "lamb"


def guess_sex(*texts):
    t = " ".join(x or "" for x in texts).lower()
    if re.search(r"\bwether", t):
        return "Wether"
    if re.search(r"\bram\b|\bram lamb|\bbuck\b|\bmale\b", t):
        return "Ram"
    if re.search(r"\bewe|\bfemale|\bgilt|\bdoe\b", t):
        return "Ewe"
    return ""
