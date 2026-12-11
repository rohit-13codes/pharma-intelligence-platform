const assert = require("node:assert/strict")
const { chromium } = require("playwright-core")
const { accounts } = require("./auth-helper.cjs")

const base = process.env.PIAP_BROWSER_URL
if (!base) throw new Error("Set PIAP_BROWSER_URL to the verification frontend.")

async function run() {
  const browser = await chromium.launch({
    channel: process.env.PIAP_BROWSER_CHANNEL || "msedge", headless: true, chromiumSandbox: true,
  })
  const credentials = accounts()
  try {
    const admin = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const errors = []
    admin.on("pageerror", (error) => errors.push(error.message))
    const signin = async (page, role) => {
      await page.getByRole("heading", { name: "Sign in to PIAP" }).waitFor()
      await page.getByLabel("Username", { exact: true }).fill(credentials[role].username)
      await page.getByLabel("Password", { exact: true }).fill(credentials[role].password)
      await page.getByRole("button", { name: "Sign in", exact: true }).click()
    }
    const visit = async (page, label) => {
      const nav = page.getByRole("navigation", { name: "PIAP navigation" })
      await nav.getByRole("link", { name: label, exact: true }).click()
      await page.getByRole("heading", { name: label, exact: true, level: 1 }).waitFor()
    }
    await admin.goto(base)
    const blocked = await admin.request.get(new URL("/api/commerce/financials", base).href)
    assert.equal(blocked.status(), 401)
    await signin(admin, "administrator")
    await visit(admin, "User profile")
    await admin.getByRole("heading", { name: "Change password" }).waitFor()
    await visit(admin, "User management")
    await admin.getByRole("table", { name: "User accounts" }).waitFor()
    await visit(admin, "Roles and permissions")
    await admin.getByRole("group", { name: "Granted permissions" }).waitFor()
    await visit(admin, "Audit logs")
    await admin.getByRole("table", { name: "Audit events" }).waitFor()
    await visit(admin, "Return quarantine")
    await admin.getByLabel("Inspection status").selectOption("")
    await admin.getByRole("table", { name: "Quarantined returns" }).waitFor()
    const storage = await admin.evaluate(() => ({ local: localStorage.length, session: sessionStorage.length,
                                                exposedCookie: document.cookie.includes("piap_") }))
    assert.deepEqual(storage, { local: 0, session: 0, exposedCookie: false })
    await admin.getByRole("button", { name: "Sign out" }).click()
    await admin.getByRole("heading", { name: "Sign in to PIAP" }).waitFor()
    assert.equal((await admin.request.get(new URL("/api/dashboard", base).href)).status(), 401)
    assert.deepEqual(errors, [])

    const viewer = await browser.newPage({ viewport: { width: 390, height: 844 } })
    await viewer.goto(new URL("#users", base).href)
    await signin(viewer, "viewer")
    await viewer.getByRole("heading", { name: "Access denied" }).waitFor()
    assert.equal(await viewer.getByRole("link", { name: "User management" }).count(), 0)
    for (const [page, hidden] of [
      ["Medicines", ["Add medicine", "Edit medicine", "Deactivate medicine"]],
      ["Inventory", ["Receive stock", "Record sale", "Dispose stock"]],
      ["Batches", ["Register batch"]],
      ["Suppliers", ["Add supplier", "Edit supplier", "Link medicine"]],
    ]) {
      await visit(viewer, page)
      if (page === "Medicines" || page === "Suppliers") {
        await viewer.getByRole("button", { name: /^View / }).first().click()
        await viewer.getByRole("button", { name: "Close details" }).waitFor()
      }
      for (const label of hidden) {
        assert.equal(await viewer.getByRole("button", { name: label, exact: true }).count(), 0, label)
      }
    }
    await visit(viewer, "User profile")
    assert.equal(await viewer.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    assert.equal((await viewer.request.get(new URL("/api/auth/audit", base).href)).status(), 403)
    console.log("Day 5 Edge verification passed at 1440 and 390 px.")
  } finally {
    await browser.close()
  }
}

run().catch((error) => { console.error(error); process.exitCode = 1 })
