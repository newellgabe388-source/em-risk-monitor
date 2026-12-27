"""Taiwan's statistics bureau (DGBAS), no key, Open Government Data License v1.0. Consumer prices only."""
from __future__ import annotations

import json
from datetime import date

from ..http import FetchError, Http
from .base import frame
from .cbc import month_end

NAME = "Taiwan statistics bureau"
ONLY = "TWN"
CODE = "A030101015"
URL = "https://nstatdb.dgbas.gov.tw/dgbasAll/webMain.aspx?sdmx/" + CODE + "/1...M&startTime=2004-01&endTime={year}-12"
PAGE = "https://data.gov.tw/en/datasets/6019"


def parse(text: str) -> list[tuple[date, float]]:
    """Inflation over 12 months from the index of all items. This equals the bureau's published rate to two decimals."""
    data = json.loads(text)["data"]
    dimensions = data["structure"]["dimensions"]
    if [v["name"] for v in dimensions["series"][0]["values"]] != ["總指數"]:   # "all items"
        raise ValueError("not the index of all items")
    periods = [v["id"].split("-M") for v in dimensions["observation"][0]["values"]]
    (series,) = data["dataSets"][0]["series"].values()
    # A month that is not published yet is given as zero.
    index = {(int(periods[int(k)][0]), int(periods[int(k)][1])): v[0] for k, v in series["observations"].items() if v and v[0]}
    return [(month_end(y, m), round((v / index[y - 1, m] - 1) * 100, 2)) for (y, m), v in index.items() if (y - 1, m) in index]


def fetch(countries, http: Http):
    url = URL.format(year=date.today().year)
    try:
        values = parse(http.get(url))
        if not values:
            raise FetchError("no data returned")
        return frame([{"country": ONLY, "series": "cpi_yoy", "obs_date": when, "value": value, "unit": "% y/y", "freq": "M",
                       "source": NAME, "source_series": f"Consumer price index, all items ({CODE})", "source_url": PAGE,
                       "published_at": None, "is_projection": False} for when, value in values]), []
    except FetchError as e:
        problem = str(e)
    except (ValueError, KeyError, TypeError, IndexError) as e:
        problem = f"unexpected response format ({type(e).__name__})"
    http.forget(url)
    return frame([]), [f"Consumer prices: {problem}"]
