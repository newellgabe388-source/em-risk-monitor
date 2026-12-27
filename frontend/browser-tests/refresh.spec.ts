import { expect, type Page, test } from "@playwright/test";

async function openMonitor(page: Page) {
  const health = {
    revision: "initial", live_revision: "morning", interval_hours: 6, next_refresh: null,
    refreshing: false, refresh_failed: false, headlines_checked: null,
  };
  const calls = { equity: 0, global: 0 };
  await page.route("**/api/health", (route) => route.fulfill({ json: health }));
  await page.route("**/api/equity/daily*", (route) => {
    calls.equity++;
    return route.fulfill({ json: { state: "off", errors: [] } });
  });
  await page.route("**/api/global", (route) => {
    calls.global++;
    return route.fulfill({ json: { state: "off", errors: [], series: [] } });
  });
  await page.goto("/", { waitUntil: "networkidle" });
  expect(calls).toEqual({ equity: 1, global: 1 });
  const poll = () => page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  return { health, calls, poll };
}

test("an open overview refreshes live feeds on schedule and skips headline-only changes", async ({ page }) => {
  const { health, calls, poll } = await openMonitor(page);
  health.revision = "new headlines";
  await Promise.all([page.waitForResponse("**/api/overview*"), poll()]);
  expect(calls).toEqual({ equity: 1, global: 1 });

  health.live_revision = "afternoon";
  await poll();
  await expect.poll(() => calls).toEqual({ equity: 2, global: 2 });
});

test("Check now and reconnect refresh both live feeds even when revisions are unchanged", async ({ page }) => {
  const { calls, poll } = await openMonitor(page);
  if (page.viewportSize()!.width < 640) {
    await page.getByRole("button", { name: "Menu" }).click();
    await page.locator("header summary").filter({ hasText: /^Checked/ }).click();
  } else {
    await page.getByRole("button", { name: /^Checked/ }).click();
  }
  await page.getByRole("button", { name: "Check now" }).click();
  await expect.poll(() => calls).toEqual({ equity: 2, global: 2 });

  await page.route("**/api/health", (route) => route.abort(), { times: 1 });
  await poll();
  const offline = page.getByText(/Connection lost/);
  await expect(offline).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect(offline).toBeHidden();
  await expect.poll(() => calls).toEqual({ equity: 3, global: 3 });
});

test("daily moves keep their dates, sort both ways and stay off printed share reports", async ({ page }) => {
  const result = {
    state: "ok", end: "2026-01-09", errors: [], share_mover: "IND",
    markets: [{ iso3: "IND", performance: { day: -4.5 } }, { iso3: "BRA", performance: { day: 2.5 } }],
  };
  await page.route("**/api/equity/daily*", route => route.fulfill({ json: result }));
  await page.goto("/");
  const table = page.getByRole("region", { name: "Country ranking" });
  const shares = table.getByRole("button", { name: "Shares" });
  await expect(page.getByText("Largest share move")).toBeVisible();
  await expect(page.getByText("Jan 9, 2026", { exact: true }).first()).toBeVisible();
  await expect(table.getByRole("row", { name: /^India/ })).toContainText("−4.5%");
  expect(await table.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
  await expect(table.getByRole("row", { name: /^Saudi Arabia/ }).locator("td").first()).toHaveText("–");
  await shares.click();
  await expect(table.getByRole("link").first()).toHaveText("Brazil");
  await shares.click();
  await expect(table.getByRole("link").first()).toHaveText("India");
  await table.getByRole("button", { name: "Currency" }).click();
  expect(await table.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
  await expect(table.getByRole("columnheader", { name: /^Currency/ })).toHaveAttribute("aria-sort", "descending");
  await page.emulateMedia({ media: "print" });
  await expect(shares).toBeHidden();
  await expect(table.getByText("−4.5%")).toBeHidden();
  await expect(page.getByText("Largest share move")).toBeHidden();
  await page.emulateMedia({ media: "screen" });
  await page.getByRole("button", { name: "12-month risk" }).click();
  await expect(table.getByText("12 mo.")).toBeVisible();
  await page.getByRole("button", { name: "Daily moves" }).click();
  await expect(shares).toBeVisible();
});

test("risk levels and point changes are explained next to returns and on the country page", async ({ page }) => {
  const response = page.waitForResponse(r => r.url().endsWith("/api/overview"));
  await page.goto("/");
  const data = await (await response).json();
  const market = data.countries[0];
  const table = page.getByRole("region", { name: "Country ranking" });
  const row = table.getByRole("row").filter({ has: page.getByRole("link", { name: market.name, exact: true }) });
  await expect(row).toContainText(market.band);
  await expect(row).toContainText(market.score.toFixed(1));
  await expect(page.getByText("Higher scores mean more country risk.")).toBeVisible();
  await page.getByText("How to read the score").click();
  const guide = page.locator("details[open]").filter({ hasText: "How to read the score" });
  await expect(guide).toContainText("Changes are in points");
  await expect(guide).toContainText("excludes share prices");
  await expect(guide.getByRole("list", { name: "Risk bands" })).toContainText(`from ${data.bands[0].max}`);
  await row.getByRole("link").click();
  const points = page.getByRole("table", { name: "Points by risk factor" });
  await expect(points.getByRole("row", { name: /Overall score/ })).toContainText(`${market.score.toFixed(1)} / 100`);
  const period = page.getByRole("group", { name: "Period", exact: true });
  await expect(period.getByRole("button", { name: "30 days" })).toHaveAttribute("aria-pressed", "true");
  await period.getByRole("button", { name: "12 months" }).click();
  await expect(period.getByRole("button", { name: "12 months" })).toHaveAttribute("aria-pressed", "true");
  await page.getByText("Compare factor scores with last year").click();
  await expect(page.getByText(/The thin mark shows/)).toBeVisible();
});

test("a daily feed failure stays visible on the Overview and country page", async ({ page }) => {
  await page.route("**/api/equity/daily*", route => route.fulfill({ json: { state: "failed", errors: ["Unavailable"] } }));
  await page.goto("/");
  const problem = page.getByRole("alert").filter({ hasText: "Daily share indexes could not be loaded" });
  await expect(problem).toBeVisible();
  await page.getByRole("region", { name: "Country ranking" }).getByRole("link", { name: "Brazil" }).click();
  await expect(page.getByRole("heading", { name: "Monthly fund returns" })).toBeVisible();
  await expect(problem).toBeVisible();
  await page.unroute("**/api/equity/daily*");
  await problem.getByRole("button", { name: "Try again" }).click();
  await expect(problem).toBeHidden();
});
