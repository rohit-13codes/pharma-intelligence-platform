const assert = require("node:assert/strict")
const { randomBytes } = require("node:crypto")
const { readdirSync, readFileSync } = require("node:fs")
const { resolve } = require("node:path")
const { chromium } = require("playwright-core")
const { signIn } = require("./auth-helper.cjs")

const base = process.env.PIAP_BROWSER_URL
if (!base) throw new Error("Set PIAP_BROWSER_URL to the verification frontend.")
const outbox = resolve(__dirname, "../../.local/auth-mail")
const username = "test-" + randomBytes(10).toString("hex")
const email = username + "@example.test"
const password = randomBytes(20).toString("base64url")
const newPassword = randomBytes(20).toString("base64url")

function localLink(action) {
  for (const filename of readdirSync(outbox).filter((name) => name.endsWith(".json"))) {
    const item = JSON.parse(readFileSync(resolve(outbox, filename), "utf8"))
    if (item.to === email && new URL(item.link).hash.startsWith("#" + action + "=")) {
      assert.match(item.delivery, /LOCAL DEVELOPMENT ONLY/)
      return item.link
    }
  }
  throw new Error("Verification outbox message is missing.")
}

async function login(page, value) {
  await page.getByLabel("Username", { exact: true }).fill(username)
  await page.getByLabel("Password", { exact: true }).fill(value)
  await page.getByRole("button", { name: "Sign in", exact: true }).click()
}

async function run() {
  const browser = await chromium.launch({
    channel: process.env.PIAP_BROWSER_CHANNEL || "msedge", headless: true, chromiumSandbox: true,
  })
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
    const admin = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const errors = []
    for (const tab of [page, admin]) tab.on("pageerror", (error) => errors.push(error.message))
    await page.goto(base)
    await page.getByRole("button", { name: "Sign up", exact: true }).click()
    await page.getByLabel("Full name").fill("Example Applicant")
    await page.getByLabel("Email", { exact: true }).fill(email)
    await page.getByLabel("Username").fill(username)
    await page.getByLabel("Password", { exact: true }).fill(password)
    await page.getByRole("button", { name: "Show password", exact: true }).focus()
    await page.keyboard.press("Enter")
    assert.equal(await page.getByLabel("Password", { exact: true }).getAttribute("type"), "text")
    await page.getByRole("button", { name: "Hide password", exact: true }).click()
    assert.equal(await page.getByLabel("Password", { exact: true }).getAttribute("type"), "password")
    await page.getByLabel("Confirm password", { exact: true }).fill(newPassword)
    await page.getByRole("button", { name: "Sign up", exact: true }).click()
    await page.getByRole("alert").getByText("Passwords must match.").waitFor()
    await page.getByLabel("Confirm password", { exact: true }).fill(password)
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    await page.getByRole("button", { name: "Sign up", exact: true }).click()
    await page.getByRole("status").getByText(/Local development only/).waitFor()

    await page.evaluate((hash) => { window.location.hash = hash }, new URL(localLink("verify")).hash)
    await page.getByLabel("Password", { exact: true }).fill(password)
    assert.equal(new URL(page.url()).hash, "")
    await page.getByRole("button", { name: "Verify email" }).click()
    await page.getByRole("status").getByText(/pending administrator approval/).waitFor()
    await page.getByRole("button", { name: "Back to sign in" }).click()
    await login(page, password)
    await page.getByRole("alert").getByText(/pending administrator approval/).waitFor()
    assert.equal((await page.request.get(new URL("/api/dashboard", base).href)).status(), 401)

    await signIn(admin, base)
    await admin.goto(base)
    await admin.getByRole("link", { name: "Registration approvals", exact: true }).click()
    const row = admin.getByRole("row").filter({ hasText: username })
    await row.getByText("Pending approval").waitFor()
    await row.getByRole("button", { name: "Approve" }).click()
    await admin.getByRole("button", { name: "Confirm approval" }).click()
    await admin.getByRole("status").getByText(/Viewer role/).waitFor()
    await login(page, password)
    await page.getByRole("button", { name: "Sign out" }).click()
    await page.getByRole("button", { name: "Forgot password?" }).click()
    await page.getByLabel("Email", { exact: true }).fill(email)
    await page.getByRole("button", { name: "Request reset link" }).click()
    await page.getByRole("status").getByText(/Local development only/).waitFor()
    await page.goto(localLink("reset"))
    await page.getByLabel("New password", { exact: true }).fill(newPassword)
    await page.getByLabel("Confirm password", { exact: true }).fill(newPassword)
    await page.getByRole("button", { name: "Reset password" }).click()
    await page.getByRole("status").getByText(/Password updated/).waitFor()
    await page.getByRole("button", { name: "Back to sign in" }).click()
    await login(page, newPassword)
    await page.getByRole("button", { name: "Sign out" }).waitFor()
    const profile = await page.request.get(new URL("/api/auth/profile", base).href)
    assert.deepEqual((await profile.json()).roles, ["viewer"])
    assert.equal(await page.getByRole("link", { name: "Registration approvals" }).count(), 0)
    assert.deepEqual(errors, [])
    console.log("Registration verified in Edge at 390 px and 1440 px.")
  } finally {
    await browser.close()
  }
}

let finished = false
process.once("beforeExit", () => {
  if (!finished) {
    console.error("Edge exited before the registration workflow completed.")
    process.exitCode = 1
  }
})
run().catch((error) => {
  const detail = String(error).replaceAll(password, "[redacted]").replaceAll(newPassword, "[redacted]")
  console.error(detail)
  process.exitCode = 1
}).finally(() => { finished = true })
