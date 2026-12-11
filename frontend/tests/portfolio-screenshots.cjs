const assert = require("node:assert/strict")
const { mkdirSync } = require("node:fs")
const { resolve } = require("node:path")
const { chromium } = require("playwright-core")
const { signIn } = require("./auth-helper.cjs")

const base = new URL(process.env.PIAP_BROWSER_URL ?? "http://127.0.0.1:5174/")
if (base.origin !== "http://127.0.0.1:5174") throw new Error("Use the isolated screenshot frontend on port 5174.")
const output = resolve(__dirname, "../../documentation/screenshots")
const routes = [
  ["overview", "Commercial overview", ".recharts-surface"],
  ["medicines", "Medicines", "table[aria-label='Medicine catalog']"],
  ["inventory", "Inventory", "table[aria-label='Stock balances']"],
  ["batches", "Batches", "table[aria-label='Batch register']"],
  ["advanced-analytics", "Advanced Analytics", "table[aria-label='Top-selling medicines']"],
  ["demand-forecasting", "Demand Forecasting", "table[aria-label='Forecast evaluation']"],
  ["inventory-intelligence", "Inventory Intelligence", "table[aria-label='Inventory intelligence']"],
  ["business-insights", "Business Insights", "[aria-label='Recommendations']"],
  ["sales-management", "Sales Management", "table[aria-label='Sales invoices']"],
  ["purchase-orders", "Purchase Orders", "table[aria-label='Purchase orders']"],
  ["financial-analytics", "Financial Analytics", "table[aria-label='Profitability breakdown']"],
  ["reports", "Reports and Exports", "button:has-text('Download CSV')"],
  ["users", "User management", "table[aria-label='User accounts']"],
  ["audit", "Audit logs", "table[aria-label='Audit events']"],
  ["quarantine", "Return quarantine", "table[aria-label='Quarantined returns']"],
]

async function capture() {
  mkdirSync(output, { recursive: true })
  const browser = await chromium.launch({ channel: "msedge", headless: true, chromiumSandbox: true })
  try {
    for (const mobile of [false, true]) {
      const page = await browser.newPage({ viewport: mobile ? { width: 390, height: 844 } : { width: 1440, height: 1000 } })
      page.setDefaultTimeout(20000)
      async function save(name, options = {}) {
        await page.evaluate(() => document.fonts.ready)
        await page.screenshot({ path: resolve(output, `${name}${mobile ? "-mobile" : ""}.png`),
          animations: "disabled", ...options })
      }

      await page.goto(base.href)
      await page.getByRole("heading", { name: "Sign in to PIAP" }).waitFor()
      await save("login")
      await page.getByRole("button", { name: "Sign up", exact: true }).click()
      await page.getByRole("heading", { name: "Create your PIAP account" }).waitFor()
      await save("registration")
      await signIn(page, base.href)
      await page.reload()
      await page.getByRole("navigation", { name: "PIAP navigation" }).waitFor()
      for (const [hash, name, ready] of routes) {
        if (mobile && !["overview", "inventory"].includes(hash)) continue
        await page.goto(new URL("#" + hash, base).href)
        await page.getByRole("heading", { name, level: 1, exact: true }).waitFor()
        await page.locator(ready).first().waitFor()
        if (mobile) {
          assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, name)
          await page.locator("main").evaluate((element) => element.scrollIntoView({ block: "start" }))
        }
        const masks = hash === "audit" ? [page.locator("tbody td:nth-child(2), tbody td:nth-child(4)")] : []
        await save(hash, { mask: masks, maskColor: "#657780" })
      }
      await page.close()
    }
    console.log("Captured 21 genuine screenshots from the isolated synthetic demo.")
  } finally {
    await browser.close()
  }
}

let finished = false
process.once("beforeExit", () => { if (!finished) process.exitCode = 1 })
capture().catch((error) => {
  console.error(error.message)
  process.exitCode = 1
}).finally(() => { finished = true })
