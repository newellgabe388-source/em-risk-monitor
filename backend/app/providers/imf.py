"""IMF DataMapper API (World Economic Outlook, no key).

WEO mixes history with forecasts and the API does not say where forecasts start.
We treat the current year and later as projections and never score them. The most
recent completed years can still be IMF staff estimates.
"""
from __future__ import annotations

import json
from datetime import date

from ..http import FetchError, Http
from .base import frame

NAME = "IMF"
BASE = "https://www.imf.org/external/datamapper/api/v1"

SERIES = {
    "gdp_growth": ("NGDP_RPCH", "% y/y"),
    "gov_debt": ("GGXWDG_NGDP", "% of GDP"),
    "fiscal_balance": ("GGXCNL_NGDP", "% of GDP"),
    "current_account": ("BCA_NGDPD", "% of GDP"),
}


def parse(text: str, series: str, code: str, unit: str, wanted: set[str], this_year: int) -> list[dict]:
    values = json.loads(text).get("values", {}).get(code)
    if not values:
        raise FetchError(f"{code}: no data returned")
    return [{
        "country": iso3, "series": series, "obs_date": f"{year}-12-31", "value": value,
        "unit": unit, "freq": "A", "source": NAME, "source_series": f"WEO {code}",
        "source_url": f"https://www.imf.org/external/datamapper/{code}@WEO",
        "published_at": None, "is_projection": int(year) >= this_year,
    } for iso3, by_year in values.items() if iso3 in wanted
      for year, value in by_year.items() if int(year) >= 2000]


def fetch(countries, http: Http):
    rows, errors = [], []
    wanted = {c.iso3 for c in countries}
    for series, (code, unit) in SERIES.items():
        url = f"{BASE}/{code}/{'/'.join(sorted(wanted))}"
        try:
            rows += parse(http.get(url), series, code, unit, wanted, date.today().year)
        except FetchError as e:
            http.forget(url)
            errors.append(str(e))
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            http.forget(url)
            errors.append(f"{code}: unexpected response format ({type(e).__name__})")
    return frame(rows), errors
