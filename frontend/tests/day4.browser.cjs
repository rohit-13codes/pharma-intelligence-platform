const { signIn } = require("./auth-helper.cjs")
const assert = require("node:assert/strict")
const { randomBytes } = require("node:crypto")
const { chromium } = require("playwright-core")

const base = process.env.PIAP_BROWSER_URL
if (!base) throw new Error("Set PIAP_BROWSER_URL to the frontend backed by the verification database.")

async function run() {
  const browser = await chromium.launch({ channel: process.env.PIAP_BROWSER_CHANNEL || "msedge",
    headless: true, chromiumSandbox: true })
  const errors = []
  const marker = "D4-" + randomBytes(4).toString("hex").toUpperCase()
  const batch = marker + "-B"
  const date = (offset = 0) => new Date(Date.now() + offset * 86400000).toISOString().slice(0, 10)
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, acceptDownloads: true })
    page.on("pageerror", (error) => errors.push(error.message))
    await signIn(page, base)
    await page.goto(base)
    const nav = page.getByRole("navigation", { name: "PIAP navigation" })
    async function visit(name) {
      await nav.getByRole("link", { name, exact: true }).click()
      await page.getByRole("heading", { name, exact: true, level: 1 }).waitFor()
    }
    async function post(path, data) {
      const response = await page.request.post(new URL("/api/" + path, base).href, {
        headers: { Origin: new URL(base).origin }, data,
      })
      assert.equal(response.status(), 201, await response.text())
    }
    await post("medicines", { sku: marker, name: "Fictional verification item", generic_name: "Demo",
      brand: "QA", category: "Verification", manufacturer: "Demo", purchase_price: 2, selling_price: 5, reorder_level: 2 })
    await post("suppliers", { code: marker, name: "Fictional verification supplier", contact_name: "Demo",
      email: "qa@example.com", phone: "555-0100", address: "Demo address" })
    await post("suppliers/" + marker + "/medicines", { sku: marker })
    await post("batches", { batch_number: batch, sku: marker, manufactured_on: date(-1), expires_on: date(60) })

    await visit("Purchase Orders")
    const draft = page.getByRole("form", { name: "New purchase order" })
    await draft.getByLabel("Supplier code").fill(marker)
    await draft.getByLabel("Expected delivery").fill(date(2))
    await draft.getByLabel("Medicine SKU 1").fill(marker)
    await draft.getByLabel("Quantity 1").fill("5")
    await draft.getByLabel("Unit cost (USD) 1").fill("2")
    await draft.getByRole("button", { name: "Create draft" }).click()
    for (const step of ["Submit for approval", "Approve", "Mark ordered"]) {
      if (step === "Approve" || step === "Mark ordered") {
        const number = await page.getByRole("heading", { name: /^PO-/ }).textContent()
        const actor = step === "Approve" ? "manager" : "administrator"
        await signIn(page, base, actor)
        if (step === "Approve") {
          const response = await page.request.post(new URL("/api/commerce/purchase-orders/" + number + "/status", base).href, {
            headers: { Origin: new URL(base).origin }, data: { status: "Approved" },
          })
          assert.equal(response.status(), 200)
          continue
        }
        await page.reload()
        await page.getByRole("searchbox", { name: "Search" }).fill(number)
        await page.getByRole("button", { name: "View", exact: true }).click()
      }
      await page.getByRole("button", { name: step, exact: true }).click()
      await page.getByRole("button", { name: "Confirm status change" }).click()
    }
    const receipt = page.getByRole("form", { name: "Receive goods" })
    await receipt.getByLabel("Delivery receipt reference").fill(marker + "-R")
    await receipt.getByLabel("Batch number 1").fill(batch)
    await receipt.getByLabel("Quantity 1").fill("3")
    await receipt.getByRole("button", { name: "Post receipt" }).click()
    await page.getByText(/Partially Received · Delivery/).waitFor()

    await visit("Sales Management")
    const invoice = page.getByRole("form", { name: "New invoice" })
    await invoice.getByLabel("Medicine SKU 1").fill(marker)
    await invoice.getByLabel("Quantity 1").fill("1")
    await invoice.getByLabel("Unit price (USD) 1").fill("5")
    await invoice.getByLabel("Discount (%)").fill("10")
    await invoice.getByLabel("Tax (%)").fill("5")
    await invoice.getByRole("button", { name: "Preview invoice" }).click()
    await page.getByText("$4.73", { exact: true }).waitFor()
    await page.getByRole("button", { name: "Confirm and post invoice" }).click()
    await page.getByRole("table", { name: "Invoice allocations" }).getByText(batch, { exact: true }).waitFor()
    await page.getByRole("button", { name: "Reverse invoice", exact: true }).click()
    const reverse = page.getByRole("form", { name: "Confirm full reversal" })
    await reverse.getByLabel("Reason").fill("Verification return")
    await reverse.getByRole("button", { name: "Return all invoice items" }).click()
    await page.getByText(/Reversed · Cost of goods sold/).waitFor()

    await visit("Financial Analytics")
    await page.getByRole("table", { name: "Profitability breakdown" }).waitFor()
    await page.getByLabel("Profitability grouping").selectOption("products")
    await page.getByRole("searchbox").fill(marker)
    await page.getByRole("table", { name: "Profitability breakdown" }).getByText(marker, { exact: true }).waitFor()

    await visit("Data Import")
    await page.getByLabel("Dataset").selectOption("sales")
    await page.getByRole("form", { name: "Import file" }).getByLabel("Import file").setInputFiles({ name: "sales.csv", mimeType: "text/csv", buffer: Buffer.from(
      "reference,sku,sold_on,quantity,unit_price,unit_cost,cost_source\n" +
      `${marker}-SALE,${marker},${date(-1)},2,5.00,2.00,Fictional verification\n`
    ) })
    await page.getByRole("button", { name: "Validate and preview" }).click()
    await page.getByRole("table", { name: "Import preview" }).getByText(marker + "-SALE", { exact: true }).waitFor()
    await page.getByRole("button", { name: "Confirm import" }).click()
    await page.getByText("1 added, 0 unchanged.", { exact: true }).waitFor()

    await visit("Reports and Exports")
    await page.getByLabel("Report", { exact: true }).selectOption("monthly-sales")
    const csv = page.waitForEvent("download")
    await page.getByRole("button", { name: "Download CSV" }).click()
    assert.equal((await csv).suggestedFilename(), "piap-monthly-sales.csv")
    const excel = page.waitForEvent("download")
    await page.getByRole("button", { name: "Download Excel" }).click()
    assert.equal((await excel).suggestedFilename(), "piap-monthly-sales.xlsx")

    const pdf = page.waitForEvent("download")
    await page.getByRole("button", { name: "Download PDF" }).click()
    assert.equal((await pdf).suggestedFilename(), "piap-monthly-sales.pdf")

    await visit("Demand Forecasting")
    await page.getByRole("table", { name: "Rolling-origin model comparison" }).waitFor()
    await page.getByLabel("Rolling evaluation window").selectOption("validation")
    assert.equal(await page.getByLabel("Rolling evaluation window").inputValue(), "validation")

    await page.setViewportSize({ width: 390, height: 844 })
    for (const [name, table] of [
      ["Sales Management", "Sales invoices"], ["Purchase Orders", "Purchase orders"],
      ["Financial Analytics", "Profitability breakdown"], ["Reports and Exports", null],
      ["Data Import", "Import history"],
    ]) {
      await visit(name)
      if (table) await page.getByRole("table", { name: table, exact: true }).waitFor()
      const fits = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
      assert.equal(fits, true, `${name} overflows at 390 px`)
    }
    assert.deepEqual(errors, [])
    console.log("Day 4 Edge workflows passed at 1440 px and all five Day 4 pages fit at 390 px.")
  } finally {
    await browser.close()
  }
}

run().catch((error) => { console.error(error); process.exitCode = 1 })
