// Regenerate the dated README and social preview from a running local instance.
import { chromium } from "playwright";
import { fileURLToPath } from "node:url";

const browser = await chromium.launch();
try {
  // Exclude both personal feeds from the public image, regardless of layout or credentials.
  const page = await browser.newPage({ viewport: { width: 1748, height: 915 }, deviceScaleFactor: 1.5, timezoneId: "UTC" });
  await page.route("**/api/equity/daily*", route => route.fulfill({ json: { state: "off", errors: [] } }));
  await page.route("**/api/global", route => route.fulfill({ json: { state: "off", errors: [], series: [] } }));
  const overview = page.waitForResponse(r => r.url().endsWith("/api/overview"));
  await page.goto("http://127.0.0.1:8000/", { waitUntil: "networkidle" });
  const data = await (await overview).json();
  if (data.demo || !data.monitor?.scored || data.refresh.days > 1 || data.sources.some(s => s.affects_scores && s.status !== "ok"))
    throw new Error("A recent successful refresh with real observations is required for a public preview.");
  await page.getByRole("region", { name: "Country ranking" }).waitFor();
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: fileURLToPath(new URL("../docs/dashboard.png", import.meta.url)) });
} finally {
  await browser.close();
}
