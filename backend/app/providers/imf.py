"""IMF DataMapper API (World Economic Outlook, no key).

WEO mixes history with forecasts and the API does not say where forecasts start.
We treat the current year and later as projections and never score them. The most
recent completed years can still be IMF staff estimates.

The API accepts country codes in the path but returns every country, so we filter here.
"""
from __future__ import annotations

import json
from datetime import date

from ..http import FetchError, Http
from .base import frame, named, supplied

NAME = "IMF"
BASE = "https://www.imf.org/external/datamapper/api/v1"

SERIES = {
    "gdp_growth": ("NGDP_RPCH", "% y/y"),
    "gov_debt": ("GGXWDG_NGDP", "% of GDP"),
    "fiscal_balance": ("GGXCNL_NGDP", "% of GDP"),
    "current_account": ("BCA_NGDPD", "% of GDP"),
}

# Only for countries that the World Bank leaves out, as countries.yaml says. The last number turns billions into dollars.
INSTEAD = {
    "unemployment": ("LUR", "% of labour force", 1),
    "gdp_usd": ("NGDPD", "current USD", 1e9),
}


def parse_vintage(text: str, code: str) -> tuple[str, str | None]:
    """Which WEO edition the numbers come from, and the date it was published."""
    info = json.loads(text)["indicators"][code]
    return info.get("source") or "World Economic Outlook", (info.get("last-modified") or "")[:10] or None


def parse(text: str, series: str, code: str, unit: str, wanted: set[str], this_year: int,
          edition: str = "World Economic Outlook", published: str | None = None, scale: float = 1) -> list[dict]:
    values = json.loads(text).get("values", {}).get(code)
    if not values:
        raise FetchError(f"{code}: no data returned")
    return [{
        "country": iso3, "series": series, "obs_date": f"{year}-12-31", "value": value and value * scale,
        "unit": unit, "freq": "A", "source": NAME, "source_series": f"{edition} {code}",
        "source_url": f"https://www.imf.org/external/datamapper/{code}@WEO",
        "published_at": published, "is_projection": int(year) >= this_year,
    } for iso3, by_year in values.items() if iso3 in wanted
      for year, value in by_year.items() if int(year) >= 2000]


def fetch(countries, http: Http):
    rows, errors = [], []
    about = f"{BASE}/indicators"
    try:
        catalogue = http.get(about)
        json.loads(catalogue)["indicators"]
    except (FetchError, ValueError, KeyError, TypeError) as e:
        http.forget(about)
        catalogue = None
        errors.append(f"publication dates unavailable: {e if isinstance(e, FetchError) else 'unexpected response format'}")
    jobs = [(series, code, unit, 1, supplied(countries, series, "imf")) for series, (code, unit) in SERIES.items()]
    jobs += [(series, *how, named(countries, series, "imf")) for series, how in INSTEAD.items()]
    for series, code, unit, scale, members in jobs:
        if not members:
            continue
        wanted = {c.iso3 for c in members}
        url = f"{BASE}/{code}/{'/'.join(sorted(wanted))}"
        try:
            vintage = parse_vintage(catalogue, code) if catalogue else ("World Economic Outlook", None)
            rows += parse(http.get(url), series, code, unit, wanted, date.today().year, *vintage, scale)
        except FetchError as e:
            http.forget(url)
            errors.append(str(e))
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            http.forget(url)
            errors.append(f"{code}: unexpected response format ({type(e).__name__})")
    return frame(rows), errors
