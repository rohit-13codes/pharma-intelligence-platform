export type Account = { id: string; username: string; active: boolean; roles: string[]; permissions: string[]; session_expires_at: string }

let refreshInFlight: Promise<boolean> | undefined
let revision = 0

export async function refreshSession() {
  if (!refreshInFlight) {
    const refresh = async () => {
      const response = await fetch("/api/auth/refresh", { method: "POST" })
      if (response.ok) revision += 1
      return response.ok
    }
    refreshInFlight = (navigator.locks ? navigator.locks.request("piap-session-refresh", refresh) : refresh())
      .finally(() => { refreshInFlight = undefined })
  }
  return refreshInFlight
}

export async function apiFetch(path: string, options?: RequestInit) {
  const originalRevision = revision
  let response = await fetch(path, options)
  if (response.status === 401 && !options?.signal?.aborted) {
    if (originalRevision !== revision || await refreshSession()) {
      response = await fetch(path, options)
    }
    if (response.status === 401) window.dispatchEvent(new Event("piap-session-ended"))
  }
  return response
}

export async function authRequest<T>(path: string, method = "GET", body?: object): Promise<T> {
  const options: RequestInit = { method }
  if (body) {
    options.headers = { "Content-Type": "application/json" }
    options.body = JSON.stringify(body)
  }
  const url = "/api/auth/" + path
  const response = path === "login" || path === "logout" ? await fetch(url, options) : await apiFetch(url, options)
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new Error(typeof data?.detail === "string" ? data.detail : "Check the fields and try again.")
  }
  return response.status === 204 ? undefined as T : response.json()
}
