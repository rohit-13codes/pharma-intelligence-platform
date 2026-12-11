const { readFileSync } = require("node:fs")

function accounts() {
  const path = process.env.PIAP_BROWSER_CREDS
  if (!path) throw new Error("Set PIAP_BROWSER_CREDS to the ignored verification account file.")
  return JSON.parse(readFileSync(path, "utf8"))
}

async function signIn(page, base, role = "administrator") {
  const { username, password } = accounts()[role]
  const response = await page.request.post(new URL("/api/auth/login", base).href, {
    headers: { Origin: new URL(base).origin }, data: { username, password },
  })
  if (!response.ok()) throw new Error("Verification sign-in failed with HTTP " + response.status())
}

module.exports = { accounts, signIn }
