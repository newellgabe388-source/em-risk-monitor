# Data sources

Every source was called on 22 December 2026. Only FRED needs a key, which is free. FRED's replies with a working key had not been tested when this was written.

| Source | Used for | Frequency | Terms |
|---|---|---|---|
| [World Bank Indicators API](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392) | Unemployment, interest burden, reserves, external debt, governance | Annual | [CC BY 4.0](https://data.worldbank.org/summary-terms-of-use) for most datasets; attribution required |
| [IMF DataMapper API](https://www.imf.org/external/datamapper/api/help) (World Economic Outlook) | Growth, government debt, fiscal balance, current account | Annual, updated April and October | [IMF terms](https://www.imf.org/en/about/copyright-and-terms): reuse with attribution; commercial reuse needs permission |
| [BIS statistics API](https://stats.bis.org/api-doc/v1/) | Exchange rates, inflation, policy rates | Daily and monthly | [BIS terms](https://data.bis.org/help/legal): reuse with attribution, no implied endorsement |
| [Geopolitical Risk Index](https://www.matteoiacoviello.com/gpr_country.htm) (Caldara and Iacoviello) | Geopolitical news intensity | Monthly, updated at the start of the month | CC BY: credit the authors |
| [GDELT DOC API](https://www.gdeltproject.org/about.html) | Headlines. Never scored | Continuous | Any use, with a citation and a link to the GDELT Project |
| [FRED API](https://fred.stlouisfed.org/docs/api/fred/) | Global conditions. Never scored, never stored | Daily, published with a delay | [API terms](https://fred.stlouisfed.org/docs/api/terms_of_use.html) and [legal terms](https://fred.stlouisfed.org/legal/): personal and educational use; no storing or caching; restrictions on AI use |

Cite the index as: Caldara, Dario and Matteo Iacoviello (2022), "Measuring Geopolitical Risk," *American Economic Review* 112(4), pp. 1194–1225. Data downloaded from https://www.matteoiacoviello.com/gpr.htm on the retrieval date shown in the app.

Headlines belong to their publishers. The app stores the headline, link, publisher and date, never the article.

Read the linked terms yourself before publishing or using the data commercially. This table is a summary, not legal advice.

## Series

| Indicator | Source code | Notes |
|---|---|---|
| Real GDP growth | IMF `NGDP_RPCH` | |
| Government gross debt | IMF `GGXWDG_NGDP` | General government |
| Fiscal balance | IMF `GGXCNL_NGDP` | General government |
| Current account | IMF `BCA_NGDPD` | |
| Inflation | BIS `WS_LONG_CPI`, unit 771 | 12-month change |
| Policy rate | BIS `WS_CBPOL` | Month-end |
| Exchange rate | BIS `WS_XRU` | Daily, local currency per USD |
| Unemployment | World Bank `SL.UEM.TOTL.ZS` | ILO model estimate, not each country's own figure |
| Interest payments | World Bank `GC.XPN.INTP.RV.ZS` | **Central** government, unlike the IMF debt series |
| FX reserves | World Bank `FI.RES.TOTL.MO` | Months of imports |
| External debt | World Bank `DT.DOD.DECT.GN.ZS` | Not available for Malaysia, Poland or Saudi Arabia |
| Short-term debt | World Bank `DT.DOD.DSTC.IR.ZS` | Same gap |
| Geopolitical news intensity | GPR file, `GPRC_` plus the country code | Share of articles, from 1985. The latest months are preliminary |
| Broad dollar index | BIS `WS_EER`, nominal, 64 economies | Scenarios only. Monthly average |
| Fuel trade | World Bank `TX.VAL.FUEL.ZS.UN`, `TM.VAL.FUEL.ZS.UN`, `TX.VAL.MRCH.CD.WT`, `TM.VAL.MRCH.CD.WT`, `NY.GDP.MKTP.CD` | Scenarios only. Goods trade; fuel includes coal and gas |
| Global conditions | FRED `DFF`, `DGS10`, `DFII10`, `DCOILBRENTEU` | Published by the Federal Reserve Board and the US Energy Information Administration |
| Governance | World Bank `GOV_WGI_PV.EST`, `GOV_WGI_RL.EST`, `GOV_WGI_GE.EST` | The older codes (`PV.EST` and so on) no longer work |

## What is stored with every value

Source, series code, observation date, unit, link, retrieval time, publication date and a projection flag. The IMF date is the World Economic Outlook release. The World Bank date is when that database was last updated. For the geopolitical index it is the time stamp inside the file. BIS does not give one, so it is left empty.

## Check against the original sources

On 22 December 2026, `make verify` downloaded every scored value again and compared it with the dashboard: **171 values and dates across ten countries, no differences**, and all ten scores matched. World Bank and IMF figures come from the same service through a different request. BIS figures are requested one country at a time.

The source links for the IMF, BIS and the geopolitical index opened. The eight World Bank links were not tested, because the development environment blocks that site. Click one to check.

## Checks against a second source

| Check | Result |
|---|---|
| IMF growth against World Bank growth, 2010–2025, 160 country-years | Correlation 1.00, median gap 0.03 points |
| IMF current account against World Bank | Correlation 1.00, median gap 0.03 points |
| BIS inflation (yearly average) against World Bank | Correlation 0.999, median gap 0.02 points |
| BIS exchange rates against Federal Reserve H.10 rates, six currencies since 2015 | Median gap 0.03% to 0.38% (they are fixed at different times of day) |

Largest disagreement: Indian inflation in 2010–2013, where the two sources differ by 2 to 4 points. The cause has not been investigated. It affects history, not today's score.

Brazil's largest recent currency move, on 26 October 2026, appears in both series: 10.2% in BIS and 7.6% in the Federal Reserve data (log changes). It is a real move, not a data error.

## Refresh behaviour

- Responses are cached for 12 hours. `python -m app.refresh --force` ignores the cache.
- Requests to each site are spaced 0.4 seconds apart. Busy or failing servers get three retries with growing waits.
- GDELT requests are spaced six seconds apart. After three failures in a row the app stops asking until the next refresh.
- If a source fails, the last good values stay, and the dashboard shows a warning.
- Scores are saved before headlines arrive, so a slow GDELT does not hold them up.
- If the last successful download is more than 14 days old, every page says so.

## Considered but not connected

| Source | Why not yet |
|---|---|
| Equity indices | Free feeds generally restrict reuse, and index data is licensed. Needs a decision on source |
| National central banks | Ten formats for data BIS already standardises |
| IMF news pages | The site refuses automated access |
| Credit ratings | Licensed |
