"""World Bank Indicators API v2 (no key). Annual data, dated to 31 December."""
from __future__ import annotations

import json

from ..http import FetchError, Http
from .base import frame

NAME = "World Bank"
BASE = "https://api.worldbank.org/v2"

# our series id -> (World Bank code, unit)
SERIES = {
    "unemployment": ("SL.UEM.TOTL.ZS", "% of labour force"),
    "interest_burden": ("GC.XPN.INTP.RV.ZS", "% of central government revenue"),
    "reserves_months": ("FI.RES.TOTL.MO", "months of imports"),
    "external_debt": ("DT.DOD.DECT.GN.ZS", "% of GNI"),
    "short_term_debt": ("DT.DOD.DSTC.IR.ZS", "% of reserves"),
    "political_stability": ("GOV_WGI_PV.EST", "index"),
    "rule_of_law": ("GOV_WGI_RL.EST", "index"),
    "gov_effectiveness": ("GOV_WGI_GE.EST", "index"),
}

# Used by the fuel scenario, not by the risk score.
SUPPORTING = {
    "fuel_export_share": ("TX.VAL.FUEL.ZS.UN", "% of goods exports"),
    "fuel_import_share": ("TM.VAL.FUEL.ZS.UN", "% of goods imports"),
    "goods_exports": ("TX.VAL.MRCH.CD.WT", "current USD"),
    "goods_imports": ("TM.VAL.MRCH.CD.WT", "current USD"),
    "gdp_usd": ("NY.GDP.MKTP.CD", "current USD"),
}


def parse(text: str, series: str, code: str, unit: str) -> list[dict]:
    body = json.loads(text)
    if not isinstance(body, list) or len(body) < 2 or body[1] is None:
        message = body[0].get("message") if isinstance(body, list) and body else None
        raise FetchError(f"{code}: {message[0]['value'] if message else 'no data returned'}")
    meta, rows = body[0], body[1]
    if int(meta.get("pages", 1)) > 1:
        raise FetchError(f"{code}: response was split over several pages")
    return [{
        "country": r["countryiso3code"], "series": series, "obs_date": f"{r['date']}-12-31",
        "value": r["value"], "unit": unit, "freq": "A", "source": NAME, "source_series": code,
        "source_url": f"https://data.worldbank.org/indicator/{code}",
        "published_at": meta.get("lastupdated"), "is_projection": False,
    } for r in rows]


def fetch(countries, http: Http):
    rows, errors = [], []
    codes = ";".join(c.iso3 for c in countries)
    for series, (code, unit) in (SERIES | SUPPORTING).items():
        url = f"{BASE}/country/{codes}/indicator/{code}?format=json&per_page=20000&date=2000:2050"
        try:
            rows += parse(http.get(url), series, code, unit)
        except FetchError as e:
            http.forget(url)
            errors.append(str(e))
        except (ValueError, KeyError, TypeError) as e:
            http.forget(url)
            errors.append(f"{code}: unexpected response format ({type(e).__name__})")
    return frame(rows), errors
