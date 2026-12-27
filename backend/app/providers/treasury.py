"""US Treasury, no key: the three-month yield, which stands in for the return on cash in the Sharpe ratio. Context only."""
from __future__ import annotations

import math
from datetime import date, datetime

from ..http import FetchError, Http
from .base import frame, table

NAME = "US Treasury"
SITE = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
URL = SITE + "daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv"
PAGE = SITE + "TextView?type=daily_treasury_yield_curve&field_tdr_date_value={year}"
START = 2016


def parse(body: bytes) -> list[tuple[date, float]]:
    return [(datetime.strptime(r["Date"], "%m/%d/%Y").date(), float(r["3 Mo"])) for r in table(body) if r["3 Mo"].strip()]


def fetch(countries, http: Http):
    rows, this_year = [], date.today().year
    for year in range(START, this_year + 1):
        url = URL.format(year=year)
        try:
            # Past years are final. Ask again for the last one for a while, in case it was read before its last day.
            values = parse(http.get_bytes(url, hours=math.inf if year < this_year - 1 else None))
            if not values and (year < this_year or date.today().day > 7 or date.today().month > 1):
                raise FetchError("no data returned")
        except (FetchError, ValueError, KeyError, UnicodeDecodeError) as e:
            http.forget(url)
            return frame([]), [f"3-month yield {year}: {e if isinstance(e, FetchError) else f'unexpected format ({type(e).__name__})'}"]
        rows += [{"country": "USA", "series": "tbill_3m", "obs_date": when, "value": value, "unit": "% per year", "freq": "D", "source": NAME,
                  "source_series": "Daily Treasury par yield curve rates, 3 months", "source_url": PAGE.format(year=year),
                  "published_at": when, "is_projection": False} for when, value in values]
    return frame(rows), []
