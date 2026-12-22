import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const PAGES: [string, string][] = [
  ["/", "Overview"], ["/country/SAU", "Saudi Arabia"], ["/country/BRA/report", "Brazil: country risk report"],
  ["/compare", "Compare countries"], ["/portfolio", "Portfolio exposure"], ["/scenarios", "Scenarios"],
  ["/methodology", "Methodology"], ["/no-such-page", "Page not found"]];

const enterPortfolio = async (page: Page) => {
  await page.goto("/portfolio");
  await page.getByRole("button", { name: "Equal weights" }).click();
  await expect(page.getByRole("region", { name: "Countries held" })).toBeVisible();
};

for (const [path, heading] of PAGES) {
  test(`${path} works, fits the screen and is accessible`, async ({ page }) => {
    const errors: string[] = [];
    page.on("console", (m) => { if (["error", "warning"].includes(m.type())) errors.push(m.text()); });
    page.on("pageerror", (e) => errors.push(e.message));
    if (path === "/scenarios") await enterPortfolio(page);
    await page.goto(path, { waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeAttached();
    await expect(page).toHaveTitle(/\S \| Emerging Markets Risk Monitor$/);
    await expect(page.getByText("These numbers are synthetic")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations.map((v) => `${v.id}: ${v.nodes[0].html}`)).toEqual([]);
    expect(errors).toEqual([]);
  });
}

test("a country can be reached by keyboard and its score traced to a source", async ({ page }) => {
  await page.goto("/");
  const link = page.getByRole("region", { name: "Country ranking" }).getByRole("link").first();
  const name = await link.innerText();
  await link.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await expect(page.getByRole("region", { name: "Indicators" }).getByText("DEMONSTRATION").first()).toBeVisible();
});

test("scenario sliders change the result", async ({ page }) => {
  await enterPortfolio(page);
  await page.goto("/scenarios");
  const row = page.getByRole("region", { name: "Effect by scenario" }).getByRole("row", { name: /Fuel price shock/ });
  await row.getByRole("button").click();
  const before = await row.innerText();
  await page.getByRole("slider").first().fill("60");
  await expect(row).not.toHaveText(before, { useInnerText: true });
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
