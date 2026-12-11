import { useSession } from "@/AuthShell"
import { authRequest } from "@/lib/session"
import { lazy, Suspense, useEffect, useState, type ComponentType } from "react"
import { Activity, BarChart3, Boxes, CalendarClock, CircleDollarSign, LayoutDashboard, Package, Pill, TrendingUp, Truck } from "lucide-react"
import { Card, CardContent } from "@/components/ui/card"
import { loadDashboard, type Dashboard } from "@/lib/api"

const Performance = lazy(() => import("@/Performance"))
const navigation = [
  { href: "#profile", title: "User profile", icon: Activity },
  { href: "#users", title: "User management", icon: LayoutDashboard },
  { href: "#registrations", title: "Registration approvals", icon: LayoutDashboard },
  { href: "#roles", title: "Roles and permissions", icon: Boxes },
  { href: "#audit", title: "Audit logs", icon: BarChart3 },
  { href: "#quarantine", title: "Return quarantine", icon: Package },
  { href: "#overview", title: "Overview", icon: LayoutDashboard },
  { href: "#performance", title: "Revenue performance", icon: BarChart3 },
  { href: "#portfolio", title: "Product portfolio", icon: Pill },
  { href: "#advanced-analytics", title: "Advanced Analytics", icon: BarChart3 },
  { href: "#demand-forecasting", title: "Demand Forecasting", icon: TrendingUp },
  { href: "#inventory-intelligence", title: "Inventory Intelligence", icon: Boxes },
  { href: "#business-insights", title: "Business Insights", icon: Activity },
  { href: "#sales-management", title: "Sales Management", icon: CircleDollarSign },
  { href: "#purchase-orders", title: "Purchase Orders", icon: Truck },
  { href: "#financial-analytics", title: "Financial Analytics", icon: BarChart3 },
  { href: "#reports", title: "Reports and Exports", icon: Package },
  { href: "#data-import", title: "Data Import", icon: Package },
  { href: "#medicines", title: "Medicines", icon: Pill },
  { href: "#inventory", title: "Inventory", icon: Boxes },
  { href: "#batches", title: "Batches", icon: Package },
  { href: "#expiry", title: "Expiry alerts", icon: CalendarClock },
  { href: "#suppliers", title: "Suppliers", icon: Truck },
]
const access: Record<string, string> = {
  "#overview": "dashboard.read", "#performance": "dashboard.read", "#portfolio": "dashboard.read",
  "#advanced-analytics": "finance.read", "#demand-forecasting": "forecast.read",
  "#inventory-intelligence": "inventory.read", "#business-insights": "forecast.read",
  "#sales-management": "sales.read", "#purchase-orders": "purchase.read",
  "#financial-analytics": "finance.read", "#reports": "reports.export", "#data-import": "imports.manage",
  "#medicines": "catalog.read", "#inventory": "inventory.read", "#batches": "inventory.read",
  "#expiry": "inventory.read", "#suppliers": "catalog.read",
  "#users": "users.manage", "#registrations": "users.manage", "#roles": "roles.manage", "#audit": "audit.read", "#quarantine": "quarantine.read",
}
const pages: Partial<Record<string, ComponentType>> = {
  ...Object.fromEntries(["#medicines", "#inventory", "#batches", "#expiry", "#suppliers"].map((key) =>
    [key, lazy(() => import("@/business/Pages").then(({ businessPages }) => ({ default: businessPages[key]! })))])),
  "#advanced-analytics": lazy(() => import("@/intelligence/Analytics").then((module) => ({ default: module.Analytics }))),
  "#demand-forecasting": lazy(() => import("@/intelligence/Forecasts").then((module) => ({ default: module.Forecasts }))),
  "#inventory-intelligence": lazy(() => import("@/intelligence/Inventory").then((module) => ({ default: module.Inventory }))),
  "#business-insights": lazy(() => import("@/intelligence/Insights").then((module) => ({ default: module.Insights }))),
  "#sales-management": lazy(() => import("@/business/Commerce").then((module) => ({ default: module.Sales }))),
  "#purchase-orders": lazy(() => import("@/business/Commerce").then((module) => ({ default: module.Purchases }))),
  "#financial-analytics": lazy(() => import("@/business/Financial")),
  "#reports": lazy(() => import("@/business/Transfers").then((module) => ({ default: module.Reports }))),
  "#profile": lazy(() => import("@/business/SecurityPages").then((module) => ({ default: module.Profile }))),
  "#registrations": lazy(() => import("@/business/SecurityPages").then((module) => ({ default: module.Registrations }))),
  "#users": lazy(() => import("@/business/SecurityPages").then((module) => ({ default: module.Users }))),
  "#roles": lazy(() => import("@/business/SecurityPages").then((module) => ({ default: module.Roles }))),
  "#audit": lazy(() => import("@/business/SecurityPages").then((module) => ({ default: module.Audit }))),
  "#quarantine": lazy(() => import("@/business/SecurityPages").then((module) => ({ default: module.Quarantine }))),
  "#data-import": lazy(() => import("@/business/Transfers").then((module) => ({ default: module.DataImport }))),
}
const selectStyle = "rounded-lg border border-[#dbe6df] bg-white px-3 py-2 text-sm font-medium"

export default function App() {
  const { account, end } = useSession()
  const [logoutError, setLogoutError] = useState("")
  const canAccess = (href: string) => href === "#profile" || account.permissions.includes(access[href])
  const [months, setMonths] = useState("12")
  const [market, setMarket] = useState("")
  const [attempt, setAttempt] = useState(0)
  const [data, setData] = useState<Dashboard | null>(null)
  const [status, setStatus] = useState<"loading" | "error" | "ready">("loading")
  const [section, setSection] = useState(window.location.hash || "#overview")
  const BusinessPage = pages[section]
  const denied = !canAccess(section)

  useEffect(() => {
    const syncSection = () => setSection(window.location.hash || "#overview")
    window.addEventListener("hashchange", syncSection)
    return () => window.removeEventListener("hashchange", syncSection)
  }, [])

  useEffect(() => {
    if (BusinessPage) window.scrollTo({ top: 0, behavior: "instant" })
    else if (status === "ready") document.getElementById(section.slice(1))?.scrollIntoView()
  }, [BusinessPage, section, status])

  useEffect(() => {
    if (BusinessPage || denied) return
    const controller = new AbortController()
    loadDashboard(months, market, controller.signal).then((result) => {
      if (!controller.signal.aborted) {
        setData(result)
        setStatus("ready")
      }
    }).catch(() => {
      if (!controller.signal.aborted) setStatus("error")
    })
    return () => controller.abort()
  }, [months, market, attempt, BusinessPage, denied])

  return <div className="min-h-screen lg:grid lg:grid-cols-[230px_minmax(0,1fr)]">
    <a href="#main-content" onClick={(event) => { event.preventDefault(); document.getElementById("main-content")?.focus() }}
      className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-white focus:p-3">Skip to main content</a>
    <aside className="flex flex-col gap-5 bg-[#122925] px-4 py-5 text-white lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto lg:px-5 lg:py-7">
      <a href="#overview" className="flex items-center gap-3 rounded-lg lg:mb-7">
        <span className="grid size-10 place-items-center rounded-xl bg-[#baf0d9] text-[#124939]"><Activity size={23} aria-hidden="true" /></span>
        <span><span className="block text-xl leading-tight font-semibold tracking-wide">PIAP</span><span className="block text-xs text-[#bdd2cc]">Pharma Intelligence</span></span>
      </a>
      <nav aria-label="PIAP navigation" className="flex flex-wrap gap-1 lg:flex-col">
        {navigation.filter(({ href }) => canAccess(href)).map(({ href, title, icon: Icon }) => <a key={href} href={href} aria-current={section === href ? "location" : undefined}
          className={`flex items-center gap-2 rounded-lg px-3 py-2.5 text-xs font-medium hover:bg-[#24413a] lg:text-sm ${section === href ? "bg-[#2b4a42] text-white" : "text-[#d0e0dc]"}`}>
          <Icon size={16} aria-hidden="true" />{title}
        </a>)}
      </nav>
      <button className="self-start rounded-lg border border-[#bdd2cc] px-3 py-2 text-sm" onClick={() => {
        setLogoutError("")
        void authRequest("logout", "POST").then(end).catch(() => setLogoutError("Sign-out failed. Try again."))
      }}>Sign out</button>
      {logoutError && <p role="alert">{logoutError}</p>}
      <p className="mt-auto text-xs text-[#bdd2cc]">PIAP demo · Synthetic data</p>
    </aside>
    <main id="main-content" tabIndex={-1} className="mx-auto w-full min-w-0 max-w-400 space-y-6 px-4 py-7 sm:px-7 lg:px-8 lg:py-9">
      {denied ? <section><h1 className="text-2xl font-semibold">Access denied</h1>
        <p role="alert">Your account does not have access to this page.</p>
        <a className="text-[#226451] underline" href="#profile">Go to your profile</a>
      </section> : BusinessPage ? <Suspense fallback={<p role="status">Loading page…</p>}><BusinessPage /></Suspense> : <>
        <header id="overview" className="flex scroll-mt-7 flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Commercial overview</h1>
            <p className="mt-2 text-sm text-[#4d655e]">Portfolio sales across markets and therapeutic areas · Synthetic data</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <select aria-label="Market" className={selectStyle} value={market} onChange={(event) => { setStatus("loading"); setMarket(event.target.value) }}>
              <option value="">All markets</option>
              {data?.markets.map((option) => <option key={option.code} value={option.code}>{option.name}</option>)}
            </select>
            <select aria-label="Reporting period" className={selectStyle} value={months} onChange={(event) => { setStatus("loading"); setMonths(event.target.value) }}>
              <option value="3">Latest 3 months</option>
              <option value="6">Latest 6 months</option>
              <option value="12">Latest 12 months</option>
            </select>
          </div>
        </header>
        {status === "loading" && <Card><CardContent><p role="status">Loading portfolio performance…</p></CardContent></Card>}
        {status === "error" && <Card><CardContent><p role="alert">The analytics service is unavailable.</p>
          <button className="mt-3 rounded-lg bg-[#226451] px-4 py-2 text-white"
            onClick={() => { setStatus("loading"); setAttempt(attempt + 1) }}>Retry</button>
        </CardContent></Card>}
        {status === "ready" && data && (data.trend.length
          ? <Suspense fallback={<p role="status">Loading charts…</p>}><Performance data={data} /></Suspense>
          : <Card><CardContent><p role="status">No sales records are available for this selection.</p></CardContent></Card>)}
      </>}
    </main>
  </div>
}
