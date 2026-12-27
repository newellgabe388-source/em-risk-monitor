"""Daily ECB reference rates. Only used for the currency monitor, never for scores."""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from datetime import date

from ..http import FetchError, Http
from .base import frame, supplied

NAME = "ECB"
URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml"
PAGE = "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html"


def parse(text: str, countries):
    wanted = {c.currency: c.iso3 for c in supplied(countries, "ecb_fx_usd", "ecb")}
    rows = []
    for day in ET.fromstring(text).findall(".//{*}Cube[@time]"):
        when = date.fromisoformat(day.attrib["time"])
        rates = {r.attrib["currency"]: float(r.attrib["rate"]) for r in day}
        usd = rates.get("USD")
        if not usd or not math.isfinite(usd) or usd <= 0:
            continue
        for currency, iso3 in wanted.items():
            local = rates.get(currency)
            if local and local > 0 and math.isfinite(local):
                rows.append({
                    "country": iso3, "series": "ecb_fx_usd", "obs_date": when, "value": local / usd,
                    "unit": "local currency per USD", "freq": "D", "source": NAME,
                    "source_series": f"{currency}/EUR ÷ USD/EUR", "source_url": PAGE,
                    "published_at": when, "is_projection": False,
                })
    if not rows:
        raise FetchError("ECB: no matching rates")
    return frame(rows)


def fetch(countries, http: Http):
    try:
        return parse(http.get(URL), countries), []
    except (FetchError, ET.ParseError, ValueError, KeyError) as e:
        http.forget(URL)
        return frame([]), [str(e) if isinstance(e, FetchError) else "ECB: unexpected response format"]
