import { useState, type FormEvent } from "react"
import { Eye, EyeOff } from "lucide-react"
import { authRequest } from "@/lib/session"

export const authControl = "min-w-0 rounded-lg border border-[#d2e0d8] px-3 py-2"
export const authPrimary = "rounded-lg bg-[#226451] px-4 py-2 font-semibold text-white disabled:opacity-50"
export const authLink = "text-left font-medium text-[#226451] underline underline-offset-4"

const titles = {
  register: "Create your PIAP account",
  forgot: "Request a password reset",
  resend: "Request a verification link",
  verify: "Verify your email",
  reset: "Choose a new password",
}
type Mode = keyof typeof titles
export type AuthMode = Mode | "login"
const endpoints: Record<Mode, string> = {
  register: "register", forgot: "forgot-password", resend: "resend-verification",
  verify: "verify-email", reset: "reset-password",
}

export function PasswordField({ label, name, fresh = false }: { label: string; name: string; fresh?: boolean }) {
  const [visible, setVisible] = useState(false)
  const Icon = visible ? EyeOff : Eye
  return <div className="grid gap-1">
    <label htmlFor={name}>{label}</label>
    <div className="flex gap-2">
      <input id={name} name={name} className={authControl + " flex-1"} required
        type={visible ? "text" : "password"} autoComplete={fresh ? "new-password" : "current-password"}
        minLength={fresh ? 12 : undefined} maxLength={128} />
      <button type="button" className={authControl} aria-label={(visible ? "Hide " : "Show ") + label.toLowerCase()}
        onClick={() => setVisible(!visible)}><Icon size={18} aria-hidden="true" /></button>
    </div>
  </div>
}

type Result = { message: string; delivery?: "local-development" | "queued" }

export function AccountForm({ mode, token, navigate, end }: {
  mode: Mode; token: string; navigate: (mode: AuthMode) => void; end: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [result, setResult] = useState<Result>()
  const newPassword = mode === "register" || mode === "reset"
  const needsToken = mode === "verify" || mode === "reset"

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    if (newPassword && values.password !== values.confirm_password) {
      setError("Passwords must match.")
      return
    }
    setError("")
    setBusy(true)
    try {
      const data = await authRequest<Result>(endpoints[mode], "POST", needsToken ? { ...values, token } : values)
      if (mode === "reset") end()
      setResult(data ?? { message: "Password updated. Sign in with your new password." })
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The request failed. Try again.")
    } finally {
      setBusy(false)
    }
  }

  return <>
    <h1 className="text-2xl font-semibold">{titles[mode]}</h1>
    {mode === "register" && <p className="text-sm text-slate-600">
      Verify your email and wait for administrator approval before signing in.
    </p>}
    {result ? <div role="status" className="space-y-2 rounded-lg bg-emerald-50 p-3">
      <p>{result.message}</p>
      {result.delivery === "local-development" && <p className="text-sm">Local development only. Check the PIAP development outbox for the link. No email was sent.</p>}
    </div> : <form aria-label={titles[mode]} className="grid gap-3" onSubmit={(event) => void submit(event)}>
      {mode === "register" && <>
        <label className="grid gap-1">Full name<input className={authControl} name="full_name" autoComplete="name" required maxLength={120} /></label>
        <label className="grid gap-1">Username<input className={authControl} name="username" autoComplete="username"
          required minLength={3} maxLength={64} pattern="[A-Za-z0-9][A-Za-z0-9._\-]*"
          title="Start with a letter or digit. Use letters, digits, periods, underscores and hyphens." /></label>
      </>}
      {!needsToken && <label className="grid gap-1">Email<input className={authControl} name="email" type="email" autoComplete="email" required maxLength={254} /></label>}
      {mode === "verify" && <p className="text-sm text-slate-600">Enter the password you chose when you signed up.</p>}
      {(newPassword || mode === "verify") && <PasswordField label={mode === "reset" ? "New password" : "Password"} name="password" fresh={newPassword} />}
      {newPassword && <>
        <p className="text-sm text-slate-600">Use 12 to 128 characters.</p>
        <PasswordField label="Confirm password" name="confirm_password" fresh />
      </>}
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <button className={authPrimary} disabled={busy || (needsToken && !token)}>{busy ? "Submitting…" : {
        register: "Sign up", forgot: "Request reset link", resend: "Request verification link",
        verify: "Verify email", reset: "Reset password",
      }[mode]}</button>
    </form>}
    <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
      <button className={authLink} onClick={() => navigate("login")}>Back to sign in</button>
      {mode === "verify" && <button className={authLink} onClick={() => navigate("resend")}>Request another link</button>}
      {mode === "reset" && <button className={authLink} onClick={() => navigate("forgot")}>Request another link</button>}
    </div>
  </>
}
