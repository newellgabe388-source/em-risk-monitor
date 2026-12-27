# Sharing a public demo

This is an independent research project for a small audience. The application runs locally by default. A public link needs a dedicated, continuously running host, a domain and an HTTPS reverse proxy. There is no account system. Apart from what CalPERS has published itself, use hypothetical positions only.

## What the demo can show

A visitor can start from the market with the highest score, trace that score to its sources, read the latest headlines, compare share markets and see what a shock would cost a whole fund. The Portfolio page offers three starting points:

- **CalPERS' disclosed shares.** Real, public and dated June 30, 2025. They are not what CalPERS holds today.
- **Index fund stand-in.** An estimate, labelled as one.
- **Your own mix.** It starts with an example that puts 1% of an imaginary $100 billion fund in each market and represents no institution.

CalPERS' public [asset and liability management FAQ](https://www.calpers.ca.gov/about/organization/facts-at-a-glance/asset-liability-management/alm-faqs) gives context on why a total portfolio perspective matters to a pension investor. The monitor does not implement CalPERS policy, know its current positions or model benefit payments.

## Launch checklist

Read the repository as a stranger would before you share it. `INTERVIEW_NOTES.md` and the LinkedIn draft at the end of this page are written for you, not for visitors.

Deleting `INTERVIEW_NOTES.md` is not enough, because earlier commits contain it and anyone can open them in a public repository. The clean way is a new repository that starts from the current files, without those notes, this draft or the old history. Set your commit email to GitHub's no-reply address first. Check that `.env` and the contents of `data/` are not in it.

1. Review the attribution, display and redistribution terms for each [data source](../DATA_SOURCES.md), including the country CSV exports, news and preview image. Check that the intended audience and use fit those terms. Three deserve a careful look:
   - **CalPERS** allows copying from its website for [personal and educational use](https://www.calpers.ca.gov/conditions-of-use) only. Keep the project free of charge, keep the source lines, and do not use its logo. If in doubt, ask CalPERS before you host the list of securities.
   - **Nasdaq's daily indexes** are for personal use. A public copy never shows them. They can appear on the personal Overview, country pages and Equity markets. For a screenshot or recording use the restricted server or the preview script below. On Equity markets choose **Monthly fund returns**.
   - **Taiwan's open data** may be used only with the credit on the Methodology page.
2. Use a clean checkout on an always-on machine, a dedicated unprivileged service account, and a persistent data directory. Leave AI and FRED credentials out. Never use the same data directory as a test database. Headlines download about 120 MB a day, so check the host's traffic allowance.
3. Build once and run the release checks below. Install the Playwright browser on the test machine with `cd frontend && npx playwright install chromium`. Run the commands from the repository root.

```sh
make setup
make check
make browser-test
make refresh
make verify
```

4. On the host, set the following in a private `.env` file in the repository root. Substitute the actual DNS name for the example. Set the data directory to the location of the verified database.

```dotenv
PUBLIC_HOST=risk.example.org
REFRESH_INTERVAL_HOURS=6
DATA_DIR=./data
PORT=8000
```

5. Run `make run` from the repository root under a process supervisor. Use **one process and one replica** so there is one writer and one scheduler. Keep the application bound to loopback. Use a supervisor that restarts it after a crash or reboot. A service that sleeps while idle will miss updates.
6. Put the HTTPS reverse proxy on the same host, forward the original Host header to `127.0.0.1:8000`, and restrict inbound traffic to the proxy. Allow only the intended hostname. Apply request rate limits and a small body limit, for example 16 KB. Disable API caching and logging of request bodies and query strings. Custom weight calculations can be expensive. Load-test the intended audience before launch.
7. Check the public URL in a fresh browser. Confirm the preview image loads, source dates are current, the country pages work directly, and a browser that stays open picks up the next download. Check that every market has a headline and that **Equity markets** offers no daily view. Choose **Your own mix**, change it, then clear it. Monitor source failures separately from basic server availability.

Setting `PUBLIC_HOST` disables AI generation, cached AI output and FRED requests even if credentials are present. It also suppresses raw provider errors. Blank keeps the local-only mode. The dashboard sends weights and fund size in request bodies. They are saved in that browser. Do not enter confidential financial information.

### Local checks before opening the proxy

With the example hostname configured and the app running, these commands should return the schedule, reject an unrecognized host with HTTP 400, and reject the AI call with HTTP 403, respectively.

```sh
curl -H 'Host: risk.example.org' http://127.0.0.1:8000/api/health
curl -i -H 'Host: wrong.example.org' http://127.0.0.1:8000/api/health
curl -i -X POST -H 'Host: risk.example.org' -H 'X-Requested-By: em-risk-monitor' http://127.0.0.1:8000/api/countries/BRA/briefing
```

The health endpoint describes the process, database revision and schedule. Check `/api/overview` for source status and model coverage. An HTTP 200 alone cannot confirm a successful download.

## Preview and walkthrough

The [preview image](dashboard.png) is a dated capture of public data. To replace it, run `node frontend/snapshot.mjs` with a verified dashboard at `http://127.0.0.1:8000`. Check the date and attribution, include the updated image with the release, and confirm `https://<your-domain>/dashboard.png` is served. The live charts always read the API. The preview file is static.

For a short demo, read the first line of the overview aloud and open that market. Follow its biggest change to a dated source. Then open **Portfolio**, point out the status and date under the title, and choose **Stress test these shares**. Move one shock and read the effect in dollars.

A screen recording of that path, about 30 seconds long, shows more than the picture does.

## Draft for LinkedIn

> Which emerging market would you look at first today, and why?
>
> I built a dashboard to answer that. It scores eleven markets from 0 to 100 on public data covering growth, government debt, currencies, foreign debt, politics and interest rates. For each one it shows what changed, where every number came from and the latest headlines.
>
> Then it asks what that means for shares: how much each market swings, which ones fall together, and what a selloff would cost a large pension fund, in dollars. The example uses holdings that a real fund has published.
>
> What I cared about was honesty. Missing data stays visible. Each score shows how far it could move with other weights. A second program downloads the data again and recomputes the results to check the first.
>
> It is an independent learning project, not a forecast and not investment advice. What would you add?

Add the verified public URL and repository link when available. Credit the World Bank, IMF, BIS, ECB, SEC filings, Taiwan's public agencies, Caldara and Iacoviello's Geopolitical Risk Index, and GDELT for any headlines shown. If you name CalPERS, say "holdings that CalPERS published for June 30, 2025" and "not affiliated with CalPERS". Avoid suggesting institutional endorsement, current pension fund holdings, real-time pricing or predictive performance. If someone asks whether you used an AI coding assistant, say so.
