import { createContext, useContext, useEffect, useState, type FormEvent, type ReactNode } from "react"
import { Card, CardContent } from "@/components/ui/card"
import { authRequest, type Account } from "@/lib/session"
import { AccountForm, authControl, authLink, authPrimary, PasswordField, type AuthMode } from "@/AccountForm"

const Context = createContext<{ account: Account; end: () => void } | null>(null)
function readActionLink() {
  return /^#(verify|reset)=([A-Za-z0-9_-]{40,100})$/.exec(window.location.hash)
}


export function useSession() {
  const session = useContext(Context)
  if (!session) throw new Error("The authentication provider is required.")
  return session
}

export function AuthShell({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null)
  const [mode, setMode] = useState<AuthMode>("login")
  const [token, setToken] = useState("")
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  useEffect(() => {
    const openActionLink = () => {
      const action = readActionLink()
      if (!action) return
      setToken(action[2])
      setMode(action[1] === "verify" ? "verify" : "reset")
      window.history.replaceState(null, "", window.location.pathname + window.location.search)
    }
    openActionLink()
    window.addEventListener("hashchange", openActionLink)
    const end = () => setAccount(null)
    window.addEventListener("piap-session-ended", end)
    let active = true
    authRequest<Account>("profile")
      .then((profile) => { if (active) setAccount(profile) })
      .catch(() => {})
      .finally(() => { if (active) setLoading(false) })
    return () => {
      active = false
      window.removeEventListener("piap-session-ended", end)
      window.removeEventListener("hashchange", openActionLink)
    }
  }, [])

  useEffect(() => {
    if (!account) return
    const delay = Math.max(0, new Date(account.session_expires_at).getTime() - Date.now())
    const timeout = window.setTimeout(() => setAccount(null), delay)
    return () => window.clearTimeout(timeout)
  }, [account])

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    setError(""); setBusy(true)
    try {
      const next = await authRequest<Account>("login", "POST", {
        username: data.get("username"), password: data.get("password"),
      })
      setAccount(next)
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Authentication failed.")
    } finally { setBusy(false) }
  }

  function navigate(next: AuthMode) {
    setError("")
    setToken("")
    setMode(next)
  }

  if (loading) return <main className="p-6" role="status">Checking session…</main>
  if (account && mode === "login") return <Context.Provider value={{ account, end: () => setAccount(null) }}>{children}</Context.Provider>
  return <main className="grid min-h-screen place-items-center bg-[#f1f6f3] p-4">
    <Card className="w-full max-w-md"><CardContent className="space-y-5 p-6 sm:p-8">
      <p className="text-sm font-medium text-[#226451]">PIAP</p>
      {mode === "login" ? <>
        <h1 className="text-2xl font-semibold">Sign in to PIAP</h1>
        <form aria-label="Sign in" onSubmit={(event) => void signIn(event)} className="grid gap-3">
          <label className="grid gap-1">Username<input className={authControl} name="username" autoComplete="username" required maxLength={64} /></label>
          <PasswordField label="Password" name="password" />
          {error && <p role="alert" className="text-red-700">{error}</p>}
          <button className={authPrimary} disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        </form>
        <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
          <button className={authLink} onClick={() => navigate("register")}>Sign up</button>
          <button className={authLink} onClick={() => navigate("forgot")}>Forgot password?</button>
          <button className={authLink} onClick={() => navigate("resend")}>Resend verification</button>
        </div>
      </> : <AccountForm key={mode + token} mode={mode} token={token} navigate={navigate} end={() => setAccount(null)} />}
    </CardContent></Card>
  </main>
}
