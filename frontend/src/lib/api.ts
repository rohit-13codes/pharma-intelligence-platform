import { apiFetch } from "@/lib/session"
export type Market = { code: string; name: string }
type Revenue = { revenue: string }
export type Dashboard = Revenue & {
  revenue_growth: number | null
  units: number
  active_products: number
  active_markets: number
  markets: Market[]
  trend: (Revenue & { month: string })[]
  therapies: (Revenue & { name: string })[]
  products: (Revenue & { sku: string; name: string; therapy: string; units: number })[]
}

export async function loadDashboard(months: string, market: string, signal: AbortSignal): Promise<Dashboard> {
  const query = new URLSearchParams({ months })
  if (market) query.set("market", market)
  const response = await apiFetch(`/api/dashboard?${query}`, { signal })
  if (!response.ok) throw new Error("The analytics service is unavailable. Try again.")
  return response.json()
}
