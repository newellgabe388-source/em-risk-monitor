"""CalPERS' published shares, split by country, industry, company and currency. Pure: config.py reads the files in calpers/.

These are facts that CalPERS published for one date. Nothing here is estimated: a security without a country or an industry is
counted as such. What the holdings could lose is worked out in service.py, with the same code as for any other mix.
"""
from __future__ import annotations

import pandas as pd

TOP = 10   # the ten largest companies are the usual measure of concentration


def split(holdings: pd.DataFrame, by: str, fund: pd.DataFrame, least: float = 0) -> list[dict]:
    """Value in US$ million and share in %, beside the same share in an index fund. Largest first, "" (not known) last.

    `fund` is the file of the index fund: one line for each country, industry and company, with its weight in %. Parts with less than
    `least` % of the holdings are added up in one row, together with those that only the fund holds. `names` lists them."""
    value = holdings.groupby(by)["value"].sum().sort_values(ascending=False) / 1e6
    share, other = value / value.sum() * 100, fund[fund["by"] == by].set_index("name")["weight"]
    out = [{"name": name, "value": float(value[name]), "share": float(share[name]), "fund": float(other[name]) if name in other else None, "names": []}
           for name in value.index[share >= least]]
    out.sort(key=lambda r: r["name"] == "")
    if least:
        small = [name for name in value.index.union(other.index) if name and not share.get(name, 0) >= least]
        small.sort(key=lambda name: -other.get(name, 0))
        out.append({"name": "other", "names": small, **{k: float(s.reindex(small).sum()) for k, s in (("value", value), ("share", share), ("fund", other))}})
    return out


def concentration(holdings: pd.DataFrame) -> dict:
    """How much depends on few companies. `effective` is the number of equally large holdings that would be as concentrated."""
    share = holdings.groupby(holdings["company"].where(holdings["company"] != "", holdings["name"]))["value"].sum() / holdings["value"].sum()
    return {"companies": len(share), "top": float(share.nlargest(TOP).sum() * 100), "effective": float(1 / (share ** 2).sum())}


def quality(holdings: pd.DataFrame) -> list[dict]:
    """How each part of the list got its country. A company that belongs to no single one is a group of its own."""
    how = holdings["match"].where(holdings["country"] != "", "no country").where(holdings["match"] != "", "not matched")
    g = holdings.groupby(how)["value"]
    rows = pd.DataFrame({"value": g.sum() / 1e6, "securities": g.size()}).sort_values("value", ascending=False)
    return [{"how": how, "value": float(r["value"]), "share": float(r["value"] / rows["value"].sum() * 100), "securities": int(r["securities"])}
            for how, r in rows.iterrows()]


def currencies(table: dict, codes: set[str], most: int = 10) -> dict:
    """Shares, forward contracts and what is left, in US$ million, for the currencies in `codes`. A forward contract that sells the
    currency has a minus sign, so adding the two gives the exposure to the exchange rate. The smallest are added up in one row."""
    rows = [{"names": [c], "shares": table["equity"].get(c, 0) / 1000, "forwards": table["forwards"].get(c, 0) / 1000}
            for c in {**table["equity"], **table["forwards"]} if c in codes]
    rows.sort(key=lambda r: -r["shares"])
    add = lambda part: {"names": [n for r in part for n in r["names"]], **{k: sum(r[k] for r in part) for k in ("shares", "forwards")}}
    net = lambda r: {**r, "net": r["shares"] + r["forwards"]}
    return {"rows": [net(r) for r in rows[:most] + ([add(rows[most:])] if len(rows) > most else [])], "total": net(add(rows))}
