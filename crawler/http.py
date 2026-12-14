"""Small HTTP helper: polite, retrying, standard library only."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 BeattySireTracker/1.0")

# Wait between requests so the sale sites see a light, steady load.
DELAY_SECONDS = 0.6
_last = [0.0]


def fetch(url, data=None, headers=None, tries=3, timeout=40):
    """Return the response body as text. `data` (dict) is sent as JSON."""
    hdrs = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        hdrs.update(headers)
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        hdrs.setdefault("Content-Type", "application/json")
    err = None
    for attempt in range(tries):
        wait = DELAY_SECONDS - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        req = urllib.request.Request(url, data=body, headers=hdrs,
                                     method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            err = e
            if e.code in (400, 401, 403, 404):
                break
        except Exception as e:  # network hiccup: retry
            err = e
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"fetch failed for {url}: {err}")


def fetch_json(url, data=None, headers=None):
    return json.loads(fetch(url, data=data, headers=headers))


def qs(params):
    return urllib.parse.urlencode(params)
