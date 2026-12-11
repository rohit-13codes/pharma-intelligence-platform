const { signIn } = require("./auth-helper.cjs")
const assert = require("node:assert/strict")
const { chromium } = require("playwright-core")

async function run() {
  const base = process.env.PIAP_BROWSER_URL
  if (!base) throw new Error("Set PIAP_BROWSER_URL to the frontend backed by the verification database.")
  const browser = await chromium.launch({
    channel: process.env.PIAP_BROWSER_CHANNEL || "msedge", headless: true, chromiumSandbox: true,
  })
  const routes = [
    ["advanced-analytics", "Advanced Analytics", "Monthly sales trend"],
    ["demand-forecasting", "Demand Forecasting", "Daily retail demand"],
    ["inventory-intelligence", "Inventory Intelligence", "Inventory health"],
    ["business-insights", "Business Insights", "Recommendations"],
  ]
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    page.setDefaultTimeout(20000)
    const errors = []
    page.on("pageerror", (error) => errors.push(error.message))
    await signIn(page, base)
    await page.goto(base)
    const nav = page.getByRole("navigation", { name: "PIAP navigation" })
    async function visit(name) {
      await nav.getByRole("link", { name, exact: true }).click()
      await page.getByRole("heading", { name, exact: true, level: 1 }).waitFor()
    }

    await visit("Advanced Analytics")
    await page.getByRole("heading", { name: "Retail data quality" }).waitFor()
    const updated = page.waitForResponse((res) => res.url().includes("/intelligence/analytics?months=3"))
    await page.getByLabel("Reporting period", { exact: true }).selectOption("3")
    assert.equal((await updated).status(), 200)
    await page.getByLabel("Category", { exact: true }).selectOption("Cardiovascular")
    await page.getByRole("table", { name: "Top-selling medicines" }).waitFor()
    await page.getByRole("button", { name: /^Filter by/ }).first().click()
    await page.getByRole("button", { name: /Clear SKU filter/ }).waitFor()
    await page.getByLabel("Seasonal grouping").selectOption("month")
    await page.getByText("Seasonal values", { exact: true }).click()
    await page.getByRole("table", { name: "Seasonal demand values" }).waitFor()

    await visit("Demand Forecasting")
    await page.getByRole("heading", { name: "Daily retail demand" }).waitFor()
    await page.getByLabel("Forecast horizon").selectOption("7")
    await page.getByText("7-day forecast units", { exact: true }).waitFor()
    await page.getByLabel("Category", { exact: true }).selectOption("Respiratory")
    await page.getByLabel("Evaluation split").selectOption("test")
    assert.equal(await page.getByRole("table", { name: "Forecast evaluation" }).getByRole("row").count(), 6)
    await page.getByText("Daily actual and forecast values", { exact: true }).focus()
    await page.keyboard.press("Enter")
    await page.getByRole("table", { name: "Daily demand values" }).waitFor()

    await visit("Inventory Intelligence")
    await page.getByRole("table", { name: "Inventory intelligence" }).waitFor()
    await page.getByLabel("Inventory status").selectOption("shortage")
    await page.getByLabel("XYZ class").selectOption("Z")
    await page.getByRole("table", { name: "Inventory intelligence" }).waitFor()
    await page.getByLabel(/^Stock policy for/).first().click()
    await page.getByText("Daily units standard deviation", { exact: true }).first().waitFor()
    await page.getByRole("button", { name: "Next", exact: true }).click()
    await page.getByText(/Page 2 of/).waitFor()

    const failing = "**/api/intelligence/insights?*"
    await page.route(failing, (route) => route.fulfill({ status: 503, json: { detail: "Verification service error" } }))
    await visit("Business Insights")
    await page.getByRole("alert").getByText("Verification service error").waitFor()
    await page.unroute(failing)
    await page.getByRole("button", { name: "Retry", exact: true }).click()
    await page.getByRole("list", { name: "Recommendations" }).waitFor()
    await page.getByLabel("Insight type").selectOption("Replenishment")
    await page.getByLabel("Priority").selectOption("High")
    await page.getByText("High priority · Replenishment").first().waitFor()
    await page.getByText("Calculation", { exact: true }).first().waitFor()
    await page.getByRole("searchbox", { name: "Search", exact: true }).fill("unlisted browser verification sku")
    await page.getByText("No recommendations match these filters.", { exact: true }).waitFor()

    await page.setViewportSize({ width: 390, height: 844 })
    for (const [hash, name, loaded] of routes) {
      await page.goto(new URL(`#${hash}`, base).href)
      await page.getByRole("heading", { name, exact: true, level: 1 }).waitFor()
      if (hash === "business-insights") {
        await page.getByRole("list", { name: loaded }).waitFor()
      } else {
        await page.getByRole("heading", { name: loaded, exact: true }).waitFor()
        await page.locator(".recharts-surface").first().waitFor()
      }
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, name)
    }
    assert.deepEqual(errors, [])
    console.log("Day 3 Edge browser verification passed on desktop and 390 px mobile.")
  } finally {
    await browser.close()
  }
}
let finished = false
process.on("beforeExit", () => {
  if (!finished) {
    console.error("Edge closed before the verification finished.")
    process.exitCode = 1
  }
})
run().catch((error) => { console.error(error); process.exitCode = 1 })
  .finally(() => { finished = true })
