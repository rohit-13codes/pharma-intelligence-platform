const { signIn } = require("./auth-helper.cjs")
const assert = require("node:assert/strict")
const { randomBytes } = require("node:crypto")
const { chromium } = require("playwright-core")

const base = process.env.PIAP_BROWSER_URL
if (!base) throw new Error("Set PIAP_BROWSER_URL to the frontend backed by the verification database.")

async function run() {
  const browser = await chromium.launch({
    channel: process.env.PIAP_BROWSER_CHANNEL || "msedge",
    headless: true,
    chromiumSandbox: true,
  })
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    page.setDefaultTimeout(12000)
    const errors = []
    page.on("pageerror", (error) => errors.push(error.message))
    const marker = "UI-" + randomBytes(5).toString("hex").toUpperCase()
    const medicine = `Verification medicine ${marker}`
    const batch = `${marker}-B`
    const date = (offset) => new Date(Date.now() + offset * 86_400_000).toISOString().slice(0, 10)
    const nav = page.getByRole("navigation", { name: "PIAP navigation" })

    async function visit(name) {
      await nav.getByRole("link", { name, exact: true }).click()
      await page.getByRole("heading", { name, exact: true, level: 1 }).waitFor()
    }

    async function form(title, values) {
      const target = page.getByRole("form", { name: title })
      for (const [label, value] of Object.entries(values)) {
        await target.getByLabel(label, { exact: true }).fill(value)
      }
      await target.getByRole("button", { name: "Save", exact: true }).click()
    }

    async function search(query, index = 0) {
      await page.getByRole("searchbox", { name: "Search", exact: true }).nth(index).fill(query)
    }

    await signIn(page, base)
    await page.goto(base, { waitUntil: "domcontentloaded" })
    await page.getByRole("heading", { name: "Commercial overview" }).waitFor()
    await page.getByRole("heading", { name: "Revenue trend" }).waitFor()
    await page.getByRole("rowheader", { name: "Cardevia" }).waitFor()
    assert.equal(await page.locator(".recharts-surface").count(), 2)

    await visit("Medicines")
    const catalog = page.getByRole("table", { name: "Medicine catalog" })
    await catalog.waitFor()
    await page.getByRole("button", { name: "Next", exact: true }).click()
    await page.getByText(/Page 2 of/).waitFor()
    await page.getByRole("button", { name: "Add medicine", exact: true }).click()
    await form("Add medicine", {
      "Medicine SKU": marker, "Medicine name": medicine, "Generic name": "Verification generic",
      Brand: "Verification brand", Category: "Verification", Manufacturer: "Verification manufacturer",
      "Purchase price (USD)": "2.50", "Selling price (USD)": "4.75", "Reorder level": "4",
    })
    await page.getByRole("heading", { name: medicine }).waitFor()
    await page.getByRole("button", { name: "Edit medicine", exact: true }).click()
    await form("Edit medicine", { "Selling price (USD)": "5.25" })
    await page.getByText("$5.25", { exact: true }).first().waitFor()
    await search(marker)
    await catalog.getByRole("cell", { name: marker, exact: true }).waitFor()
    await page.getByLabel("Category", { exact: true }).selectOption("Verification")
    await catalog.getByRole("cell", { name: marker, exact: true }).waitFor()

    await visit("Suppliers")
    await page.getByRole("button", { name: "Add supplier", exact: true }).click()
    await form("Add supplier", { "Supplier code": marker, "Supplier name": `Verification supplier ${marker}`,
      "Contact name": "Test Contact", Email: "qa@example.com", Phone: "202-555-0132", Address: "10 Demo Street" })
    await page.getByRole("button", { name: "Link medicine", exact: true }).click()
    await form("Link medicine", { "Medicine SKU": marker })
    await page.getByRole("table", { name: "Linked medicines" }).getByText(medicine).waitFor()

    await visit("Batches")
    await page.getByRole("button", { name: "Register batch", exact: true }).click()
    await form("Register batch", { "Batch number": batch, "Medicine SKU": marker,
      "Manufacture date": date(-7), "Expiry date": date(15) })
    await page.getByRole("table", { name: "Batch register" }).getByText(batch, { exact: true }).waitFor()

    await visit("Inventory")
    await page.getByRole("button", { name: "Receive stock", exact: true }).click()
    await form("Receive stock", { "Batch number": batch, "Supplier code": marker,
      Quantity: "6", "Receipt unit cost (USD)": "2.00", "Expected delivery date": date(0) })
    await page.getByText("Stock movement recorded.", { exact: true }).waitFor()
    await page.getByRole("button", { name: "Record sale", exact: true }).click()
    await form("Record sale", { "Medicine SKU": marker, Quantity: "7" })
    await page.getByRole("alert").getByText("Insufficient eligible stock").waitFor()
    await form("Record sale", { Quantity: "3" })
    await page.getByText("Stock movement recorded.", { exact: true }).waitFor()
    await search(marker)
    await page.getByLabel("Stock status").selectOption("low")
    await page.getByRole("table", { name: "Stock balances" }).getByText("Low stock", { exact: true }).waitFor()
    await search(marker, 1)
    await page.getByLabel("Transaction type").selectOption("sale")
    await page.getByRole("table", { name: "Transaction history" }).getByText(batch, { exact: true }).waitFor()

    await visit("Expiry alerts")
    await search(marker)
    const expiry = page.getByRole("table", { name: "Expiry batches" })
    await expiry.getByText(batch, { exact: true }).waitFor()
    await page.getByLabel("Expiry window").selectOption("90")
    await expiry.getByText(batch, { exact: true }).waitFor()
    await page.getByLabel("Expiry window").selectOption("expired")
    await page.getByText("No records match this view.").waitFor()

    await visit("Suppliers")
    await search(marker)
    await page.getByRole("button", { name: `View ${marker}` }).click()
    await page.getByRole("table", { name: "Purchase history" }).getByText(batch, { exact: true }).waitFor()
    await page.getByText("100% (1/1)", { exact: true }).waitFor()

    await visit("Medicines")
    await search(marker)
    await page.getByRole("button", { name: `View ${marker}` }).click()
    await page.getByRole("button", { name: "Deactivate medicine" }).click()
    await page.getByText("Medicine deactivated.").waitFor()
    await page.getByLabel("Medicine status").selectOption("inactive")
    await catalog.getByText(medicine).waitFor()

    await page.setViewportSize({ width: 390, height: 844 })
    for (const name of ["Medicines", "Inventory", "Batches", "Expiry alerts", "Suppliers"]) {
      await visit(name)
      await page.getByRole("table").first().waitFor()
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), name)
    }
    await nav.getByRole("link", { name: "Overview", exact: true }).click()
    await page.getByRole("heading", { name: "Revenue trend" }).waitFor()
    assert.deepEqual(errors, [])
    console.log("Edge passed dashboard, five pages, catalog edits, supplier links and purchases, batch registration, stock validation, expiry filters, and mobile layouts.")
  } finally {
    await browser.close()
  }
}

run().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
