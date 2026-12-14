# Beatty sire tracker

A web page that lists upcoming online sale lots sired by Beatty's Club Lambs sires.

It checks four sale sites:

- **CCI Live** (cci.auction), using the site's sire search
- **Willoughby Sales** (wlivestock.com)
- **NxtGen Online Sales** (nxtgensales.com)
- **SC Online Sales** (sconlinesales.com)

The sire list is read from [Beatty's sire page](https://beattysclublambs.com/sires/) on every run, so new sires are picked up automatically. Both current sires and frozen-semen-only sires are included.

## How it runs

A GitHub Actions workflow (`.github/workflows/update.yml`) runs the crawler every two hours from about 6 AM to 8 PM Central. It rewrites `docs/index.html` and `docs/data/lots.json` and commits them. GitHub Pages serves the `docs` folder as the public page.

To run it right away, open the **Actions** tab, pick **Update Beatty sire lots**, and click **Run workflow**.

## How lots are matched

Each lot's listed sire is compared with the Beatty sire list:

- **Match:** the sire is a Beatty sire, ignoring capital letters and punctuation (for example "TRES AMIGOS" or "Beatty Bingo").
- **Needs a look:** the listing names a Beatty sire in an unusual way, such as "Bruh or Wildcat" or "Tres 3".
- **Son of a Beatty sire:** the sire is a different ram whose listing names a Beatty sire in parentheses, such as "Sweat Treat (Tres Amigos son)". These are hidden by default.
- Semen and embryo lots are marked separately and hidden by default.

Other spellings can be added to `ALIASES` in `crawler/sires.py`.

## Running it yourself

It needs Python 3.9 or newer and nothing else:

```
python -m crawler
```

Then open `docs/index.html` in a browser.

## When a site changes

Each site has its own reader in `crawler/sites/`. If one site fails, the others still update and the page shows a warning naming the site that couldn't be checked.

This is an unofficial list and isn't affiliated with Beatty's Club Lambs or the sale sites. Check the lot page before bidding.
