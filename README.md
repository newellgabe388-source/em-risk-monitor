# Emerging Markets Risk Monitor

Which emerging markets need a closer look today, why, and what would it mean for a large pension fund? This dashboard scores eleven markets from 0 to 100 on public data and explains every change. It measures the risk of their share markets, and it analyses the emerging market shares that CalPERS, the largest public pension fund in the United States, has disclosed.

Independent educational project. It is not affiliated with CalPERS or any other institution, does not reproduce anyone's internal system, and is not investment advice.

![Public overview with daily currency moves, country risk scores, a map and markets to watch](docs/dashboard.png)

The picture is a dated snapshot with personal feeds disabled. A running copy checks for new headlines every 15 minutes and new score data every six hours. A personal copy with a FRED key also shows daily share moves. The figures themselves are published daily, monthly or yearly. There are no live trading prices. The only real holdings are those that CalPERS has published. Its full list is for June 30, 2025.

## A three-minute walkthrough

1. **Overview.** Start with the largest changes on the last trading day. Select a column to sort daily moves or risk scores, or choose **12-month risk** to compare scores with a year ago. Under **Where the risk comes from**, switch to **Uncertainty** to see how far missing data and other weights could move each score.
2. **A country.** Open a market and look at **How the score adds up**. Each factor's score times its actual weight gives the points it contributes. **What moved the score** explains the last 30 days, with an option to see 12 months. A higher score means more country risk. The model doesn't predict the chance of losing money. Share prices and headlines stay separate.
3. **Equity markets.** Sort the returns, compare up to four markets, and see which ones swing most and which move together. Switch between dollars and local money to see what the currency did.
4. **Portfolio.** It opens on the shares that CalPERS disclosed: their countries, industries and largest companies against an index fund, and where the risk comes from. Then choose **Index fund stand-in** or **Your own mix**.
5. **Stress test these shares.** Pick an event, change its size and see the effect in dollars. The events overlap, so they cannot be added up.

## Run it

You need Python 3.12+ and Node.js 20.19+. No API keys.

```bash
make setup
```
```bash
make refresh
```
```bash
make run
```

Then open http://127.0.0.1:8000. The first download takes about seven minutes, because it reads several years of fund reports one at a time. The scores are there after the first minute. Later downloads take one or two. `make run` can also start with an empty database and fetch the first data by itself.

<details><summary>Without <code>make</code> (Windows)</summary>

```
python -m venv .venv
.venv\Scripts\pip install -r backend\requirements.txt
cd frontend
npm ci
npm run build
cd ..\backend
..\.venv\Scripts\python -m app.refresh
..\.venv\Scripts\python -m app.main
```
</details>

To edit the interface with live reload, keep `make run` going and run `npm run dev` in `frontend/`.

## What it does

| Page | Question it answers |
|---|---|
| Overview | Which markets carry the most measured risk, how sure are we, what changed, and what is in the news? |
| Country | Why is this score what it is? Every indicator, value, date, source and contribution, plus the share market and recent headlines |
| Report | One country on paper: scores, drivers, evidence with sources, and limits. Print it, save it as PDF, or download the data |
| Equity markets | What did share prices do? Returns in dollars and local money, volatility, largest falls, Sharpe ratio, beta, value at risk and correlations. Kept apart from the score |
| Compare | How do two to four countries differ, now and over time? Do their currencies move together? |
| Portfolio | Where are the holdings, what drives their risk, and how much could they swing? For CalPERS' disclosed shares, an index fund, or your own mix |
| Scenarios | How might those holdings react to nine hypothetical events, and which of the answers rest on data? |
| Methodology | How is each figure worked out, why does it matter to a large investor, and does the ranking survive other weights? |

What is left to do is in [PROJECT_ROADMAP.md](PROJECT_ROADMAP.md).

## The CalPERS research mode

CalPERS publishes three different things, on three different dates. The dashboard shows each with its source and date, and never combines them.

| What | Date | Document |
|---|---|---|
| Every security of its main pension fund: a name, a number of shares and a value | June 30, 2025 | [Annual Investment Report 2024–25](https://www.calpers.ca.gov/documents/annual-investment-report-fy-2025/download?inline), PDF pages 157 to 293 |
| Size and return of the four portfolios that hold only emerging market shares, $13.92 billion together | December 31, 2025 | [Portfolio & Partnership Report](https://www.calpers.ca.gov/documents/perf-portfolio-partnership-report-as-of-december-31-2025/download?inline) |
| Shares by currency, and the ten largest stock holdings, TSMC among them | June 30, 2026 | [Annual Comprehensive Financial Report 2025–26](https://www.calpers.ca.gov/documents/acfr-2026/download?inline), PDF pages 69 and 126 |

On the Portfolio and Scenarios pages you choose what to analyse, and its status stays in view:

| Choice | Status shown | What it is |
|---|---|---|
| CalPERS' disclosed shares | Actual holdings, published by CalPERS | The emerging market part of the list of securities: $20.3 billion in 2,852 securities, 9% of its public equity |
| Index fund stand-in | Estimate, not CalPERS' holdings | The country weights of Vanguard's FTSE emerging markets fund, applied to the $13.92 billion. CalPERS does not publish what those four portfolios hold |
| Your own mix | Hypothetical | Weights that you type in, saved in your browser only |

**How the countries were found.** The list has no countries. So this project compared each line with the reports of 18 funds, most of them for the same day, by price and name. That settled 94% of the value. Another 5% was decided by hand, each with a written reason. The last 1% has no country and is shown as such. The rules are in [`calpers/mapping.yaml`](calpers/mapping.yaml).

**Next year's list.** Add the pages and printed totals of the new report to that file, point it at the fund reports for the same day, and run `make calpers`. It reads the PDF, checks the sum against CalPERS' own total, compares the countries with its totals by currency, and lists what it could not match. The dashboard only reads the files that this writes.

CalPERS allows copying from its website for [personal and educational use only](https://www.calpers.ca.gov/conditions-of-use). Its name and logo are trademarks, so do not add the logo.

## Which markets count as emerging

FTSE Russell's list is the default, because CalPERS measures its public equity against a customised FTSE index. On that list Poland has been a developed market since September 2018. It keeps its page, history and score, but it is not ranked and not part of any average. A switch on the Overview, Equity markets and Methodology pages changes the whole dashboard to MSCI's list, on which Poland is emerging. The list never changes a score.

Every class is in one file, [`config/classifications.yaml`](config/classifications.yaml), with the document it comes from, its date and the day it was last checked. Compare that file with the providers' yearly announcements: MSCI in June, FTSE Russell in September or October.

### Add a market

No code has to change. These steps were tested with Thailand, and the second program confirmed the result.

1. **`config/countries.yaml`**: add its codes, region and currency.
   ```yaml
     - {iso3: THA, iso2: TH, iso_n3: "764", name: Thailand, region: Asia, currency: THB}
   ```
2. **`config/places.yaml`**: remove its line, if it has one.
3. **`config/classifications.yaml`**: give it a class under both providers, if it has none yet.
4. **`config/news.yaml`**: under `names`, add the words that headlines use for it.
5. **`config/equity.yaml`** (optional): add a US fund that follows its share market. The SEC lists the codes of every fund in [one file](https://www.sec.gov/files/company_tickers_mf.json).
6. Run `make refresh`, `make verify`, and `make run`.

If something is missing, the app says what when it starts. If two names touch on the map, set `map_label`. The simplified world map leaves out very small places such as Singapore; such a market appears everywhere else. If a usual source has no data for the market, name another one under `sources`, as Taiwan's entry does.

## Share market data

| View | Needs | What it shows | May you publish it? |
|---|---|---|---|
| Monthly fund returns | Nothing | One US fund for each market, as reported to the US Securities and Exchange Commission. One to four months late | Yes |
| Daily indexes | A free FRED key | Nasdaq's total return index for each market, up to the last trading day | **No.** They are Nasdaq's copyright and for personal use. A public copy never shows them |

For a public screenshot of the Overview, use the preview script in the [public demo guide](docs/PUBLIC_DEMO.md) to exclude personal feeds. On Equity markets choose **Monthly fund returns**. Both views count dividends. The [risk methodology](RISK_METHODOLOGY.md#share-market-risk) explains how they differ.

## Update automatically

While running, the server checks for new data every six hours and headlines every 15 minutes. On startup it checks how long ago the last download ran. After sleep it checks for overdue work within a minute and runs one catch-up round. If no scoring source responds with data, the server retries after 15 minutes and gradually increases the wait up to the normal interval. To change the interval, edit `REFRESH_INTERVAL_HOURS` in `.env` and restart. Zero or blank turns off the server timers, including headlines.

Visible pages check the server every minute and update in place. **Checked … ago** shows when score data was downloaded. Select it to see the next check and the last headline check. **Check now** reloads saved figures and requests fresh daily indexes and global indicators on pages that use them. It does not trigger a full database download. The two live feeds also refresh on a new day, after each scheduled download and when a lost server connection recovers. A download may return the same observations, especially on weekends and holidays. Check the dates beside each series.

### Start at login on macOS

After setup, stop any manual `make run` process and run `make start-at-login` in the project folder. This creates a per-user LaunchAgent called `local.em-risk-monitor`, starts the local dashboard, and keeps it running without a terminal or open browser. The Mac must be logged in, awake and online for downloads. The dashboard stays on [this Mac](http://127.0.0.1:8000/).

- Keep the project folder in place. The service uses its Python environment, data and `.env`. Run `make stop-at-login` before moving the project, then install again in the new location.
- To restart after changing Python code or settings, run `launchctl kickstart -k "gui/$(id -u)/local.em-risk-monitor"`. Check `~/Library/Logs/em-risk-monitor.log` for startup errors.
- Run `make stop-at-login` to stop the service and remove the login item. This keeps your data. For a temporary session use `make run` and leave that terminal open.

## Headlines

Headlines for all eleven markets come from [GDELT](https://www.gdeltproject.org/), a free index of world news. No key is needed. They are context and never change a score.

- **How they arrive.** GDELT publishes lists of every article it sees, about an hour later. The server reads them every 15 minutes and keeps the few that match. After a break, or when a market is new, it goes back 24 hours.
- **What is kept.** A headline must come from one of about 50 listed publishers, name the country and contain a word on one of the six risk factors. Edit the lists in [`config/news.yaml`](config/news.yaml) and restart the server.
- **Download size.** About 5 MB for each hour of news, so about 120 MB a day. Set `catch_up_hours: 0` in that file to turn the lists off. The app then relies on GDELT's search, which answers very few requests.

To collect headlines now and count them by market, run `make headlines`.

## Sharing a demo

See the [public demo guide](docs/PUBLIC_DEMO.md) for the restricted server mode, hosting checks, preview image and an example LinkedIn post. The default server listens on loopback. Keep it private. Use hypothetical inputs only.

## With a FRED key

Optional. A key adds two things: the daily share indexes above, and a panel with the federal funds rate, the US 10-year yield, the US 10-year real yield and the oil price. Two scenarios then also show how large past moves were.

1. Get a free key at https://fred.stlouisfed.org/docs/api/api_key.html
2. Put it in `.env` as `FRED_API_KEY=your-key`, with no quotes.
3. Restart the app.

FRED's terms do not allow its data to be stored, so the app fetches it each time a page opens and keeps nothing. By using it you accept the [FRED® API Terms of Use](https://fred.stlouisfed.org/docs/api/terms_of_use.html). This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.

## Optional AI briefings

The app is complete without this. With it, each country page gets a button that writes a short briefing from that page's sourced facts. It is billed to your own Claude Console account, which is separate from a claude.ai subscription. Nothing is sent until you press the button, and your portfolio weights are never sent.

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

To use a key instead, copy `.env.example` to `.env` and fill in `ANTHROPIC_API_KEY`. Restart the app either way. The provider keeps requests for 30 days with the default model. How sentences are checked is in [RISK_METHODOLOGY.md](RISK_METHODOLOGY.md#ai-briefings).

## How incomplete data is handled

Nothing is estimated or filled in. Missing indicators drop out, the rest are re-weighted, and every score shows its coverage and how far the missing data could move it. Too little data means no score. A market without a share fund, or a security without a country, is shown as missing and left out of the sums. Details are in [RISK_METHODOLOGY.md](RISK_METHODOLOGY.md).

Every value has a status. **Delayed** is daily or monthly data published with a lag, and **Annual** is a completed year. Values marked **Too old** or **Missing** are never scored. **Not in the score** marks the two share price indicators, which are kept out on purpose. **Demonstration** marks synthetic test data and puts a banner on every page.

## Where an institution might use something like this

- A first screen: where should analysts spend time this month?
- A common starting point for a discussion between asset classes that hold the same country risk.
- A check on concentration, and a prompt for "what would hurt all of these at once?"

It would not be used alone to size a position or set a limit.

## Documents

[Architecture](ARCHITECTURE.md) · [Risk methodology](RISK_METHODOLOGY.md) · [Data sources](DATA_SOURCES.md) · [Limitations](LIMITATIONS.md) · [Roadmap](PROJECT_ROADMAP.md) · [Notes for coding agents](AGENTS.md)

## Tests

Unit tests and the type-check, on synthetic data:

```bash
make check
```

Every page in a real browser, at desktop and phone size, with an accessibility scan. Download the test browser once with `cd frontend && npx playwright install chromium`, then:

```bash
make browser-test
```

Today's real numbers. This downloads them again, for Taiwan by other routes, and works out every score, currency move and share market measure with separate code. Then it compares the two. It takes about a minute and changes nothing:

```bash
make verify
```

On Windows without `make`, use `..\.venv\Scripts\python -m app.verify` from `backend`.

## Troubleshooting

| What you see | What to do |
|---|---|
| "This needs Python 3.12 or newer" | Install it from https://www.python.org/downloads/ and open a new terminal. If a `.venv` folder is already there, delete it. Run `make setup` again |
| "Setup has not finished" | Run `make setup` and read its last lines if it stops early |
| The page does not open | The server is not running. Run `make run` and leave the terminal open |
| "Port 8000 is already in use" | The app is probably running already: open http://127.0.0.1:8000. If not, run `PORT=8001 make run` |
| "The data file is damaged" | Delete `data/monitor.duckdb`, then run `make refresh`. Everything in it can be downloaded again, except older headlines |
| "Invalid host header" | Open the app at `127.0.0.1` or `localhost`. Other names are refused on purpose |
| A source is marked as failed | The last good values are still shown. Run `make refresh` again later |
| "SEC fund filings" keeps failing | The SEC asks regular users to say who they are. Put a name and an email address in `.env` as `SEC_CONTACT` and restart |
| A market has no headline | Nothing matched in the last 30 days, or the server has not caught up yet. Run `make headlines` to see the count for each market |
