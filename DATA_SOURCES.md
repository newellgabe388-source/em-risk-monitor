# Data sources

Every source was called on December 24, 2026. Only FRED needs a key. It is free, and the app works without it.

Read the linked terms yourself before publishing or using the data commercially. The tables are summaries, not legal advice.

## For the country score

| Source | Used for | Frequency | Terms |
|---|---|---|---|
| [World Bank Indicators API](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392) | Unemployment, interest burden, reserves, external debt, governance | Annual | [CC BY 4.0](https://data.worldbank.org/summary-terms-of-use) for most datasets; attribution required |
| [IMF DataMapper API](https://www.imf.org/external/datamapper/api/help) (World Economic Outlook) | Growth, government debt, fiscal balance, current account. For Taiwan also unemployment and GDP | Annual, updated April and October | [IMF terms](https://www.imf.org/en/about/copyright-and-terms): reuse with attribution; commercial reuse needs permission |
| [BIS bulk data](https://data.bis.org/bulkdownload) and [statistics API](https://stats.bis.org/api-doc/v1/) | Exchange rates, inflation, policy rates | Daily and monthly | [BIS terms](https://data.bis.org/help/legal) |
| [Geopolitical Risk Index](https://www.matteoiacoviello.com/gpr_country.htm) (Caldara and Iacoviello) | Geopolitical news intensity | Monthly, updated at the start of the month | CC BY: credit the authors |
| Taiwan's central bank and statistics bureau | What the World Bank and the BIS lack for Taiwan | See below | See below |

Cite the index as: Caldara, Dario and Matteo Iacoviello (2022), "Measuring Geopolitical Risk," *American Economic Review* 112(4), pp. 1194–1225. Data downloaded from https://www.matteoiacoviello.com/gpr.htm on the retrieval date shown in the app.

## For Taiwan

The World Bank, the BIS and the ECB cover Taiwan only in part. Its own agencies fill the gaps, and the page for Taiwan names the agency beside every value.

| Agency | Used for | Files |
|---|---|---|
| Central Bank of the Republic of China (Taiwan) | Reserves, external debt, balance of payments, discount rate, daily exchange rate, monthly average of the share index | [Reserves](https://www.cbc.gov.tw/en/lp-699-2.html), [exchange rate](https://www.cbc.gov.tw/en/lp-700-2.html), [discount rate](https://www.cbc.gov.tw/en/lp-695-2.html), [balance of payments](https://www.cbc.gov.tw/en/cp-512-2070-5E016-2.html), [external debt](https://www.cbc.gov.tw/en/cp-515-30006-89479-2.html), [share index](https://data.gov.tw/en/datasets/10804) |
| Directorate-General of Budget, Accounting and Statistics | Consumer prices, monthly | [Dataset 6019](https://data.gov.tw/en/datasets/6019) |
| Ministry of Finance | Fuel in foreign trade, yearly. Technology in exports, monthly | Datasets [8382](https://data.gov.tw/en/datasets/8382) and [8380](https://data.gov.tw/en/datasets/8380) |
| Taiwan Stock Exchange | The TAIEX with and without dividends. Share prices and shares issued, for the weight of the chip industry and of TSMC | Datasets [11871](https://data.gov.tw/en/datasets/11871), [11755](https://data.gov.tw/en/datasets/11755), [11549](https://data.gov.tw/en/datasets/11549) and [18419](https://data.gov.tw/en/datasets/18419) |

All of it is available to the public under the [Open Government Data License, version 1.0](https://data.gov.tw/license), which allows any use if the agency is credited. The credit is on the Methodology page. Keep it there: without it, the permission ends.

- **The exchange forbids automated downloads from its website,** except for the files it offers on the government's open data platform. So the app asks for those addresses and nothing else, with three seconds between requests. They hold the current month only. The app keeps earlier days, so a daily history builds up while you use it.
- **How the ratios are worked out** and where they differ from the World Bank's: [Risk methodology](RISK_METHODOLOGY.md#taiwan).
- **Interest payments have no comparable source.** That gap stays open and visible.

## For share markets and portfolios

None of this affects a score.

| Source | Used for | Frequency | Terms |
|---|---|---|---|
| [US Securities and Exchange Commission](https://www.sec.gov/search-filings) (Form N-PORT) | Monthly return of one fund for each market, countries in the index fund, TSMC's price | Monthly figures, public one to four months later | [Anyone may copy and share it](https://www.sec.gov/about/privacy-information) |
| [US Treasury](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value=2026) | Three-month yield, as the return on cash in the Sharpe ratio | Daily | [US government work](https://www.usa.gov/government-copyright) |
| [FRED](https://fred.stlouisfed.org/docs/api/fred/), with Nasdaq's indexes | Daily total return index for each market, in the daily view only | Daily | **Personal use only.** The indexes are Nasdaq's copyright. Never stored, and never shown on a public copy |
| CalPERS | Its own securities, portfolios and currencies. See below | Yearly | [Personal and educational use](https://www.calpers.ca.gov/conditions-of-use). Its name and logo are trademarks |

The funds and their SEC codes are in [`config/equity.yaml`](config/equity.yaml). They follow indexes of MSCI, FTSE Russell and others. The app uses what the funds report about themselves. It does not use index levels or weights, which are licensed.

The SEC allows [ten requests a second](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) and asks regular users to say who they are. The app sends about two a second. To give a name, set `SEC_CONTACT` in `.env`.

## CalPERS' published reports

Every figure is copied with its document, page and date into [`calpers/disclosures.yaml`](calpers/disclosures.yaml). The app checks at the start that they add up to the totals CalPERS prints.

| Document | Used for | Date of the figures |
|---|---|---|
| [Annual Investment Report 2024–25](https://www.calpers.ca.gov/documents/annual-investment-report-fy-2025/download?inline) | Every security: a name, a number of shares and a value | June 30, 2025 |
| [Portfolio & Partnership Report](https://www.calpers.ca.gov/documents/perf-portfolio-partnership-report-as-of-december-31-2025/download?inline) | Value and return of the four emerging market portfolios | December 31, 2025 |
| Annual Comprehensive Financial Reports [2024–25](https://www.calpers.ca.gov/documents/acfr-2025/download?inline) and [2025–26](https://www.calpers.ca.gov/documents/acfr-2026/download?inline) | All public equity, shares and forward contracts by currency, the ten largest stock holdings | June 30, 2025 and 2026 |
| [Trust Level Review](https://www.calpers.ca.gov/documents/202609-invest-agenda-item06b-01-a/download?inline) and [Global Public Equity Annual Program Review](https://www.calpers.ca.gov/documents/202609-invest-agenda-item06e-01-a/download?inline) | Name of the benchmark, and how CalPERS itself measures risk | September 2026 |

Two things are left out on purpose:

- **The 2025 table of shares by currency.** Several of its row labels do not seem to fit their figures. The dashboard shows the 2026 table instead. The 2025 amounts serve only as a check, each under the currency that its row implies.
- **Futures and swaps.** The reports list them without a market value for each country, so they are not counted.

The list of securities has no countries. Country and industry come from 18 funds' filings and three shareholder reports, all named in [`calpers/mapping.yaml`](calpers/mapping.yaml). [Risk methodology](RISK_METHODOLOGY.md#from-a-list-of-names-to-countries) explains the matching.

## Which markets count as emerging

| Provider | Document | Published |
|---|---|---|
| FTSE Russell (default) | [Equity Country Classification, annual announcement](https://www.lseg.com/content/dam/ftse-russell/en_us/documents/country-classification/ftse-country-classification-update-2026.pdf). Poland's move is in the [2017 announcement](https://www.lseg.com/content/dam/ftse-russell/en_us/documents/country-classification/ftse-country-classification-update-2017.pdf) | October 6, 2026 |
| MSCI | [2026 Market Classification Review](https://www.msci.com/downloads/documents/press-releases/media-room/MSCI_2026_MCR_PR.pdf) | June 23, 2026 |

Both were read on December 24, 2026. [`config/classifications.yaml`](config/classifications.yaml) records the classes as facts and links to the documents. Do not copy index weights into it, because both providers license them.

## Context, never scored

| Source | Used for | Frequency | Terms |
|---|---|---|---|
| [European Central Bank](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html) | Recent currency moves against the dollar, worked out by this project from euro reference rates | ECB working days | [ECB copyright and attribution](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html) |
| [GDELT](https://www.gdeltproject.org/about.html): [article lists](https://blog.gdeltproject.org/announcing-the-gdelt-article-list-rss-feed/) and DOC API search | Headlines | Every 15 minutes, about an hour late | Any use, with a citation and a link to the GDELT Project |
| [FRED API](https://fred.stlouisfed.org/docs/api/fred/) | Global conditions: US interest rates and oil | Daily, published with a delay | [API terms](https://fred.stlouisfed.org/docs/api/terms_of_use.html) and [legal terms](https://fred.stlouisfed.org/legal/): personal and educational use; no storing or caching; restrictions on AI use |

Headlines belong to their publishers. The app stores the headline, link, publisher and date, never the article.

## Series

| Indicator | Source code | Notes |
|---|---|---|
| Real GDP growth | IMF `NGDP_RPCH` | |
| Government gross debt | IMF `GGXWDG_NGDP` | General government |
| Fiscal balance | IMF `GGXCNL_NGDP` | General government |
| Current account | IMF `BCA_NGDPD` | |
| Inflation | BIS `WS_LONG_CPI`, unit 771 | 12-month change. Taiwan: worked out from the bureau's index `A030101015` |
| Policy rate | BIS `WS_CBPOL` | Month-end. Taiwan: the central bank's discount rate, `EG2AM01` |
| Exchange rate | BIS `WS_XRU` | Daily, local currency per USD. Used for the score, Taiwan included |
| Unemployment | World Bank `SL.UEM.TOTL.ZS` | ILO model estimate, not each country's own figure. Taiwan: IMF `LUR` |
| Interest payments | World Bank `GC.XPN.INTP.RV.ZS` | **Central** government, unlike the IMF debt series. Not available for Taiwan |
| FX reserves | World Bank `FI.RES.TOTL.MO` | Months of imports. Taiwan: central bank `WebF3` and `BPQ2Y01`, without gold |
| External debt | World Bank `DT.DOD.DECT.GN.ZS` | Not available for Malaysia, Poland or Saudi Arabia. Taiwan: central bank table A1 and IMF `NGDPD` |
| Short-term debt | World Bank `DT.DOD.DSTC.IR.ZS` | Same gap, and the same table for Taiwan |
| Governance | World Bank `GOV_WGI_PV.EST`, `GOV_WGI_RL.EST`, `GOV_WGI_GE.EST` | The older codes (`PV.EST` and so on) no longer work |
| Geopolitical news intensity | GPR file, `GPRC_` plus the country code | Share of articles, from 1985. The latest months are preliminary |
| Daily currency monitor | ECB [90-day XML](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml) | Returns in dollars from the euro rates of nine markets. Taiwan: closing rate between banks, `FTDOpenData015`. No source for the Saudi riyal |
| Broad dollar index | BIS `WS_EER`, nominal, 64 economies | Scenarios only. Monthly average |
| Fuel trade | World Bank `TX.VAL.FUEL.ZS.UN`, `TM.VAL.FUEL.ZS.UN`, `TX.VAL.MRCH.CD.WT`, `TM.VAL.MRCH.CD.WT`, `NY.GDP.MKTP.CD` | Scenarios only. Goods trade; fuel includes coal and gas. Taiwan: finance ministry, SITC section 3 |
| Monthly share returns | SEC Form N-PORT, `monthlyTotReturn` of the fund's share class | Dividends included, costs taken off |
| Countries in the index fund | SEC Form N-PORT of Vanguard's FTSE emerging markets fund | Common and preferred shares and receipts, added up by country |
| TSMC's price and its share of the fund | SEC Form N-PORT of Franklin FTSE Taiwan and iShares MSCI Taiwan | Value ÷ number of shares at the end of each quarter |
| Return on cash | US Treasury par yield curve, three months | |
| Daily share indexes | FRED `NASDAQNQEMT` and one for each market | Live only. None for Saudi Arabia |
| Global conditions | FRED `DFF`, `DGS10`, `DFII10`, `DCOILBRENTEU` | Live only. Published by the Federal Reserve Board and the US Energy Information Administration |

## What is stored with every value

Source, series code, observation date, unit, link, retrieval time, publication date and a projection flag. The IMF date is the World Economic Outlook release. The World Bank date is when that database was last updated. For the geopolitical index it is the time stamp inside the file, and for a fund it is the day of the filing. The BIS and most of Taiwan's agencies do not give one, so it is left empty.

## Check against the original sources

On December 24, 2026, `make verify` downloaded the data again and matched all eleven scores, **188 indicator values and dates**, **30 currency moves** and **124 share market values**, with no differences. It uses separate code, and another route where a source has one:

| Data | Route of the app | Route of the check |
|---|---|---|
| BIS | Wide data files, single series if one is missing | [API, version 2](https://stats.bis.org/api-doc/v2/). It was not available on December 23 and 24, so the separate flat files were used |
| World Bank, IMF | API | The same service with another request |
| ECB | 90-day file | [Full archive](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip) |
| Taiwan | Data files, yearly balance of payments, price index | Web pages, quarterly figures, the published inflation rate |
| Share returns | All filings since 2019 | The newest filing of each fund, and every measure worked out again |

Every source link shown in the app was opened on the same day. The World Bank's ordinary page is empty for the three governance indicators, so they link to its [DataBank](https://databank.worldbank.org/source/worldwide-governance-indicators) instead.

## Checks against a second source

| Check | Result |
|---|---|
| IMF growth against World Bank growth, 2010–2025, 160 country-years | Correlation 1.00, median gap 0.03 points |
| IMF current account against World Bank | Correlation 1.00, median gap 0.03 points |
| BIS inflation (yearly average) against World Bank | Correlation 0.999, median gap 0.02 points |
| BIS exchange rates against Federal Reserve H.10 rates, six currencies since 2015 | Median gap 0.03% to 0.38% (they are fixed at different times of day) |
| Fund returns against the funds' own annual reports, ten funds, to August 31, 2025 | Within 0.2 points over one year, within 0.03 points a year over five |
| Fund returns against Nasdaq's indexes, month by month | Correlation 0.95 to 0.995 |
| TSMC's price from a fund's holding against CalPERS' value ÷ shares, June 30, 2025 and 2026 | Equal to the cent |
| Countries given to CalPERS' securities against its own totals by currency, June 30, 2025 | Ten of twelve currencies within 1%, real and rand within 2% (`make calpers`) |

The first three checks were made before Taiwan was added.

Largest disagreement: Indian inflation in 2010–2013, where the two sources differ by 2 to 4 points. The cause has not been investigated. It affects history, not today's score.

Brazil's largest recent currency move, on October 26, 2026, appears in both series: 10.2% in BIS and 7.6% in the Federal Reserve data (log changes). It is a real move, not a data error.

## Refresh behaviour

- Scheduled downloads run every six hours by default while the app runs. Both the scheduler and `make refresh` bypass the 12-hour HTTP cache. A direct `python -m app.refresh` without `--force` can reuse cached replies.
- Fund filings are the exception. A filed document never changes, so each one is downloaded once and kept. The app looks for new ones about once a day.
- Requests to each site are spaced at least 0.4 seconds apart. Busy or failing servers get three retries with growing waits.
- Headlines have their own timer. See below.
- If a source fails, the last good values stay, and the dashboard shows a warning.
- On the first download the scores are saved after about a minute, before the fund filings and headlines arrive.
- If the last successful download is more than 14 days old, every page says so.

## How headlines arrive

A running server looks for new headlines every 15 minutes, by two routes.

| Route | What it gives | Limits |
|---|---|---|
| Article lists | Every article GDELT saw in a quarter hour, as a few compressed files | Published about an hour later. About 5 MB for each hour of news. No request limit was met |
| Search (DOC API) | The last 30 days for one country in one small request | Refuses most requests. The app tries one country at a time and waits longer after each refusal |

The article lists do the work. After a break, or when a market is new, the app reads back up to 24 hours. The app keeps an English headline if its publisher is one of about 50 in [`config/news.yaml`](config/news.yaml), it names the country, and it contains a word on a risk factor. State news agencies of the covered markets are left out, and so are stories about sport, entertainment and sexual crimes. A story that several publishers carry is shown once. Headlines are shown for 30 days and stored for 90.

On December 24, 2026 the app held 215 headlines for India, 160 for China, 67 for Malaysia, 55 for Brazil, 35 for Turkey, 34 for Mexico, 25 each for Indonesia and Saudi Arabia, 18 for Poland, 14 for South Africa and 6 for Taiwan. Taiwan was added that day, so its number covers only 24 hours.

## Considered but not connected

| Source | Why not |
|---|---|
| MSCI and FTSE Russell index levels and weights | Licensed. Fund filings stand in for them |
| Other national central banks | The BIS already puts their data into one format. Taiwan's is used only because the BIS lacks it |
| Taiwan's interest payments | No open source with a comparable definition was found |
| IMF news pages | The site refuses automated access |
| Credit ratings | Licensed |
