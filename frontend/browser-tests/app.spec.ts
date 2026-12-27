import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

/** Address, main heading and, for the two pages that depend on it, what is analysed. */
const PAGES: [string, string | RegExp, string?][] = [
  ["/", "Daily market overview"], ["/country/SAU", "Saudi Arabia"], ["/country/TWN", "Taiwan"], ["/country/BRA/report", "Brazil: country risk report"],
  ["/equity", "Equity markets"], ["/compare", "Compare markets"],
  ...["calpers", "benchmark", "own"].flatMap((mode): [string, string, string][] => [["/portfolio", "Portfolio", mode], ["/scenarios", "Scenarios", mode]]),
  ["/methodology", "Methodology"], ["/no-such-page", "Page not found"]];

const isPhone = (page: Page) => page.viewportSize()!.width < 1024;
/** Follow a link of the main navigation, which sits behind a button on a phone. */
const visit = async (page: Page, name: string) => {
  if (isPhone(page)) await page.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name, exact: true }).click();
};

/** The cards that choose between CalPERS' shares, the index fund and the visitor's own mix. */
const analyse = (page: Page, name: string) => page.getByRole("group", { name: "What to analyse" }).getByText(name, { exact: true }).click();
/** Numbers as the page prints them, with a real minus sign. */
const numbers = (texts: string[]) => texts.map((t) => Number(t.replace("\u2212", "-")));

for (const theme of ["light", "dark"])
  for (const [path, heading, mode] of PAGES)
    test(`${path}${mode ? ` (${mode})` : ""} works, fits the screen and is accessible in the ${theme} theme`, async ({ page }) => {
      const errors: string[] = [];
      page.on("console", (m) => { if (["error", "warning"].includes(m.type())) errors.push(m.text()); });
      page.on("pageerror", (e) => errors.push(e.message));
      await page.addInitScript(([t, m]) => { localStorage.setItem("theme", t); if (m) localStorage.setItem("portfolio-mode", m); }, [theme, mode ?? ""]);
      await page.goto(path, { waitUntil: "networkidle" });
      await expect(page.locator("html[data-theme=dark]")).toHaveCount(theme === "dark" ? 1 : 0);
      await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
      await expect(page).toHaveTitle(/\S \| Emerging Markets Risk Monitor$/);
      await expect(page.getByText("These numbers are synthetic")).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map((v) => `${v.id}: ${v.nodes[0].html}`)).toEqual([]);
      expect(errors).toEqual([]);
    });

test("Brazil still opens from the homepage after a rebuild replaces its script", async ({ page }) => {
  let blocked = false;
  await page.route("**/assets/Country-*.js", async (route) => {
    if (!blocked) { blocked = true; await route.fulfill({ status: 404, body: "missing" }); }
    else await route.continue();
  });
  await page.goto("/");
  await page.getByRole("region", { name: "Country ranking" }).getByRole("link", { name: "Brazil", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Brazil" })).toBeVisible();
});

test("a country can be reached by keyboard and its score traced to a source", async ({ page }) => {
  await page.goto("/");
  const link = page.getByRole("region", { name: "Country ranking" }).getByRole("link").first();
  const name = await link.innerText();
  await link.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await expect(page.getByRole("region", { name: "Indicators" }).getByText("Demonstration").first()).toBeVisible();
});

test("the country menu opens a market, and Escape or a click elsewhere closes it", async ({ page }) => {
  await page.goto("/");
  const button = page.getByRole("button", { name: isPhone(page) ? "Menu" : "Countries" });
  const poland = page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Poland/ });
  await button.click();
  await expect(poland).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(poland).toBeHidden();
  await expect(button).toBeFocused();
  await button.click();
  await page.mouse.click(5, 500);   // the page margin, clear of the open menu
  await expect(poland).toBeHidden();
  await button.click();
  await poland.click();
  await expect(page.getByRole("heading", { level: 1, name: "Poland" })).toBeVisible();
  await expect(poland).toBeHidden();
  await page.getByLabel("Switch market").selectOption("India");
  await expect(page.getByRole("heading", { level: 1, name: "India" })).toBeVisible();
});

test("the theme button switches the theme and the choice is kept", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Use dark theme" }).click();
  await expect(page.locator("html[data-theme=dark]")).toHaveCount(1);
  await page.reload();
  await expect(page.locator("html[data-theme=dark]")).toHaveCount(1);
  await page.getByRole("button", { name: "Use light theme" }).click();
  await expect(page.locator("html[data-theme=dark]")).toHaveCount(0);
});

test("map, factor table and currency periods", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "20 days" }).click();
  await expect(page.getByRole("button", { name: "20 days" })).toHaveAttribute("aria-pressed", "true");

  const table = page.getByRole("region", { name: "Risk by market" });
  await table.getByRole("button", { name: "Political" }).click();
  await expect(table.getByRole("columnheader", { name: /^Political/ })).toHaveAttribute("aria-sort", "descending");
  const political = async () => (await table.locator("tbody").first().locator("tr td:nth-child(7)").allInnerTexts()).map(Number);
  const down = await political();
  expect(down).toHaveLength(10);
  expect(down).toEqual([...down].sort((a, b) => b - a));
  await table.getByRole("button", { name: "Political" }).click();
  expect(await political()).toEqual([...down].reverse());
  await page.getByRole("button", { name: "Uncertainty" }).click();
  await expect(table.getByText("Possible rank")).toBeVisible();

  const brazil = page.getByRole("group", { name: "Map of risk scores" }).getByRole("link", { name: /^Brazil, risk score/ });
  // Focus scrolls the map into view, so keep the mouse from resting on another country.
  await page.mouse.move(0, 0);
  await brazil.focus();
  if (!isPhone(page)) await expect(page.getByRole("status").filter({ hasText: "Largest contributor" })).toContainText("Brazil");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Brazil" })).toBeVisible();
});

test("headlines link to their publisher and a market without one says so", async ({ page }) => {
  await page.route("**/api/overview*", async (route) => {
    const response = await route.fetch(), body = await response.json();
    body.countries.find((c: { iso3: string }) => c.iso3 === "TUR").headline = {
      title: "Synthetic headline for a test", url: "https://example.com/story", publisher: "Example News", topic: "Monetary",
      seen_at: new Date(Date.now() - 3 * 3600e3).toISOString() };
    await route.fulfill({ response, json: body });
  });
  await page.goto("/");
  const news = page.locator("#news");
  const link = page.getByRole("link", { name: "Synthetic headline for a test" });
  await expect(news.locator(link)).toHaveAttribute("href", "https://example.com/story");
  await expect(news.locator(link)).toHaveAttribute("rel", "noreferrer");
  await expect(news.getByRole("listitem").filter({ has: link })).toContainText(/Turkey.*Monetary.*Example News.*3 h ago/s);
  await expect(news.getByText("No matching headline in the last 30 days.")).toHaveCount(9);
});

test("the chosen list of emerging markets decides who is ranked, and is kept", async ({ page }) => {
  await page.goto("/");
  const table = page.getByRole("region", { name: "Risk by market" }), apart = table.getByText(/not on the FTSE emerging list/);
  await expect(page.getByText(/^Risk in 10 emerging markets/)).toBeVisible();
  await expect(apart).toBeVisible();
  // Poland is developed for FTSE Russell: it keeps its score, below the ranked markets and without a rank.
  await expect(table.locator("tbody").last().getByRole("link")).toHaveText(["Poland"]);
  const score = await table.getByRole("row", { name: /^Poland/ }).locator("td").first().innerText();
  await page.getByRole("button", { name: "MSCI list" }).click();
  await expect(page.getByText(/^Risk in 11 emerging markets/)).toBeVisible();
  await expect(apart).toBeHidden();
  await page.reload();
  await expect(page.getByText(/^Risk in 11 emerging markets/)).toBeVisible();
  await expect(table.getByRole("row", { name: /^Poland/ }).locator("td").first()).toHaveText(score);
});

test("share markets can be sorted, compared and read as numbers", async ({ page }) => {
  await page.goto("/equity");
  const returns = page.getByRole("region", { name: "Returns by market" });
  await returns.getByRole("button", { name: "5 years" }).click();
  await expect(returns.getByRole("columnheader", { name: /^5 years/ })).toHaveAttribute("aria-sort", "descending");
  const five = numbers(await returns.locator("tbody").nth(1).locator("tr td:last-child").allInnerTexts());   // the first body is the benchmark
  expect(five).toHaveLength(10);
  expect(five).toEqual([...five].sort((a, b) => b - a));
  const before = await returns.innerText();
  await page.getByRole("button", { name: "Local currency" }).click();
  await expect(returns).not.toHaveText(before, { useInnerText: true });

  const risk = page.getByRole("region", { name: "Risk measures by market" }), long = await risk.innerText();
  await page.getByRole("group", { name: "Period for the charts and risk measures" }).getByRole("button", { name: "3 years" }).click();
  await expect(risk).not.toHaveText(long, { useInnerText: true });
  await page.getByLabel("Second market").selectOption("Mexico");
  await expect(page.getByText("Taiwan and Mexico").first()).toBeVisible();
  // Four markets at most, and the choice is in the address.
  const chart = page.getByRole("group", { name: "Choose up to four markets" });
  await expect(chart.getByRole("checkbox", { name: "Mexico" })).toBeDisabled();
  await chart.getByText("Brazil", { exact: true }).click();
  await chart.getByText("Mexico", { exact: true }).click();
  await expect(chart.getByRole("checkbox", { name: "Mexico" })).toBeChecked();
  await expect(page).toHaveURL(/c=TWN(,|%2C)CHN(,|%2C)IND(,|%2C)MEX/);
});

test("daily indexes come first where there are any, and a failure falls back to the fund returns", async ({ page }) => {
  let fail = false;
  await page.route("**/api/equity/daily*", async (route) => {
    if (fail) return route.fulfill({ json: { state: "failed", errors: ["Synthetic failure for a test"] } });
    const body = await (await route.fetch({ url: route.request().url().replace("/daily", "") })).json();
    await route.fulfill({ json: { ...body, monthly: false, missing: ["Saudi Arabia"] } });
  });
  await page.goto("/equity");
  await expect(page.getByRole("button", { name: "Daily indexes" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Live, and for personal use")).toBeVisible();
  await page.getByRole("button", { name: "Monthly fund returns" }).click();
  await expect(page.getByText("A fund stands in for each market")).toBeVisible();
  fail = true;
  await page.reload();
  await expect(page.getByRole("alert")).toContainText("Synthetic failure for a test");
  await expect(page.getByText("A fund stands in for each market")).toBeVisible();
});

test("actual holdings, an estimate and a hypothetical mix are never mixed up", async ({ page }) => {
  await page.goto("/portfolio");
  const basis = page.getByRole("region", { name: "What is analysed" });
  const list = page.getByRole("region", { name: "Largest holdings" }), size = page.getByRole("textbox", { name: "Size of the stand-in in billions of US dollars" });
  // Someone who has not typed a mix sees the shares that CalPERS disclosed.
  await expect(basis).toContainText("Actual holdings, published by CalPERS.");
  await expect(basis).toContainText("June 30, 2025");
  await expect(basis.getByRole("link").first()).toHaveAttribute("href", /^https:\/\/www\.calpers\.ca\.gov\//);
  await expect(list).toBeVisible();
  await expect(page.getByRole("heading", { name: "The four dedicated emerging market portfolios" })).toBeVisible();

  await analyse(page, "Index fund stand-in");
  await expect(basis).toContainText("Estimate, not CalPERS' holdings.");
  await expect(basis).toContainText("Source: SEC Form N-PORT");
  await expect(list).toBeHidden();
  await size.fill("20");
  await expect(page.getByRole("region", { name: "Summary" })).toBeVisible();
  await page.getByRole("link", { name: "Stress test this portfolio" }).click();
  await expect(basis).toContainText("Estimate, not CalPERS' holdings.");
  await expect(size).toHaveValue("20");
  await expect(page.getByText("Left out, because they are tests for bonds")).toBeVisible();

  await analyse(page, "Your own mix");
  await expect(basis).toContainText("Hypothetical.");
  await expect(basis.getByRole("link")).toHaveCount(0);
  await expect(page.getByText("Left out, because they are tests for bonds")).toBeHidden();
  await visit(page, "Overview");
  await expect(page.getByText("Example: a $100 billion fund")).toBeVisible();
});

test("scenario sliders change the result", async ({ page }) => {
  await page.goto("/scenarios");
  const row = page.getByRole("region", { name: "Effect by scenario" }).getByRole("row", { name: /Fuel price shock/ });
  await row.getByRole("button").click();
  await expect(page.getByRole("heading", { level: 2, name: "Fuel price shock" })).toBeVisible();
  const before = await row.innerText();
  await page.getByRole("slider").first().fill("60");
  await expect(row).not.toHaveText(before, { useInnerText: true });
  await page.getByRole("button", { name: "Restore defaults" }).click();
  await expect(row).toHaveText(before, { useInnerText: true });
});

test("a server problem is explained and can be retried", async ({ page }) => {
  const stop = (route: { fulfill: (r: object) => Promise<void> }) =>
    route.fulfill({ status: 503, json: { detail: "The data file cannot be read." } });
  await page.route("**/api/overview*", stop);
  await page.goto("/");
  await expect(page.getByText("The data file cannot be read.")).toBeVisible();
  await page.unroute("**/api/overview*", stop);
  await page.getByRole("button", { name: /try again/i }).click();
  await expect(page.getByRole("region", { name: "Country ranking" })).toBeVisible();
});

test("old data is flagged", async ({ page }) => {
  await page.route("**/api/overview*", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), refresh: { date: "2026-01-05", days: 40 } } });
  });
  await page.goto("/");
  await expect(page.getByText("last downloaded 40 days ago, on Jan 5, 2026")).toBeVisible();
});

test("a labelled example gives way to the visitor's own mix, which stays out of URLs", async ({ page }) => {
  const urls: string[] = [];
  page.on("request", (r) => urls.push(r.url()));
  await page.goto("/");
  const fund = page.locator("section").filter({ has: page.getByRole("heading", { name: "What it could mean for a fund" }) });
  await expect(fund).toContainText("Actual holdings, published by CalPERS.");
  await fund.getByRole("link", { name: "Open the portfolio" }).click();
  await analyse(page, "Your own mix");

  await expect(page.getByRole("heading", { name: "Example mix" })).toBeVisible();
  await page.getByRole("textbox", { name: /^Brazil/ }).fill("6");
  await expect(page.getByRole("heading", { name: "Your mix" })).toBeVisible();
  await page.getByRole("textbox", { name: /Hypothetical fund size/ }).fill("200");
  await expect(page.getByText("No rate for SAR")).toBeVisible();
  await page.getByText("Show each currency").click();
  await expect(page.getByRole("region", { name: "Currency contributions" })).toContainText("No rate");
  await page.getByRole("link", { name: /Stress test this mix/ }).click();
  await expect(page.getByRole("textbox", { name: /Hypothetical fund size/ })).toHaveValue("200");
  await expect(page.getByText(/On your mix, 15\.00% of the fund/)).toBeVisible();
  await expect(page.getByRole("region", { name: "Effect by scenario" })).toContainText(/\$[\d,.]+ (m|b)illion/);

  await visit(page, "Overview");
  await expect(fund).toContainText("Your mix: 15.0% of a $200 billion fund in 10 markets.");
  await fund.getByRole("link", { name: "Edit the mix" }).click();
  await page.getByRole("button", { name: "Clear" }).click();
  await page.reload();
  // Clearing is a choice too: the example must not come back by itself.
  await expect(page.getByText("Enter a weight, or start from the example.")).toBeVisible();
  await page.getByRole("button", { name: "Use the example" }).click();
  await expect(page.getByRole("region", { name: "Countries held" })).toBeVisible();
  expect(urls.some((u) => /holdings=|fund_bn=/.test(u))).toBe(false);
});

test("a new saved revision updates an open page without resetting its controls", async ({ page }) => {
  let revision = "first", overviewCalls = 0;
  await page.clock.install();
  await page.route("**/api/health", (route) => route.fulfill({
    json: { revision, interval_hours: 6, next_refresh: null, refreshing: false, refresh_failed: false, headlines_checked: null },
  }));
  await page.route("**/api/overview*", async (route) => {
    const response = await route.fetch();
    overviewCalls++;
    const body = await response.json();
    if (revision === "second") body.refresh = { date: "2026-01-05", days: 40 };
    await route.fulfill({ response, json: body });
  });
  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "20 days" }).click();
  const calls = overviewCalls;
  const poll = page.waitForResponse("**/api/health");
  await page.clock.fastForward(61000);
  await poll;
  expect(overviewCalls).toEqual(calls);
  revision = "second";
  await page.clock.fastForward(61000);
  await expect(page.getByText(/last downloaded 40 days ago/)).toBeVisible();
  await expect(page.getByRole("button", { name: "20 days" })).toHaveAttribute("aria-pressed", "true");
});
