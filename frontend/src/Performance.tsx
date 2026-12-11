import { useEffect } from "react"
import { Boxes, CircleDollarSign, Globe2, Pill } from "lucide-react"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import type { Dashboard } from "@/lib/api"
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 })
const shortUsd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 2 })
const count = new Intl.NumberFormat("en-US")
const monthName = new Intl.DateTimeFormat("en-US", { month: "short", year: "2-digit", timeZone: "UTC" })
export default function Performance({ data }: { data: Dashboard }) {
  useEffect(() => {
    const destination = window.location.hash.slice(1)
    if (destination === "performance" || destination === "portfolio") {
      document.getElementById(destination)?.scrollIntoView()
    }
  }, [])
  const metrics = [
    { label: "Net revenue", value: shortUsd.format(Number(data.revenue)), icon: CircleDollarSign },
    { label: "Units sold", value: count.format(data.units), icon: Boxes },
    { label: "Active products", value: count.format(data.active_products), icon: Pill },
    { label: "Active markets", value: count.format(data.active_markets), icon: Globe2 },
  ]
  const growth = data.revenue_growth
  const trend = data.trend.map(({ month, revenue }) => ({
    month: monthName.format(new Date(month)), revenue: Number(revenue),
  }))
  const therapy = data.therapies.map(({ name, revenue }) => ({ name, revenue: Number(revenue) }))

  return <>
    <div className="grid grid-cols-2 gap-3 xl:grid-cols-4 xl:gap-5">
      {metrics.map(({ label, value, icon: Icon }, index) => <Card key={label}>
        <CardContent className="flex min-h-32 flex-col justify-between gap-3 p-4 sm:p-5">
          <div className="flex items-center justify-between gap-1 text-xs font-semibold text-[#4d655e] sm:text-sm">
            {label}<Icon size={18} className="shrink-0 text-[#277c66]" aria-hidden="true" />
          </div>
          <div>
            <p className="text-2xl font-semibold tracking-tight sm:text-3xl">{value}</p>
            {index === 0 && growth !== null && <p className={`mt-1 text-xs font-semibold ${growth < 0 ? "text-red-700" : "text-emerald-700"}`}>
              {growth > 0 ? "+" : ""}{growth}% vs prior period
            </p>}
          </div>
        </CardContent>
      </Card>)}
    </div>
    <div id="performance" className="grid scroll-mt-6 gap-5 xl:grid-cols-[1.55fr_1fr]">
      <Card aria-labelledby="trend-title" className="min-w-0">
        <CardHeader><h2 id="trend-title" className="text-lg font-semibold">Revenue trend</h2><p className="text-sm text-[#4d655e]">Monthly net sales · USD</p></CardHeader>
        <CardContent>
          <div className="h-64 min-w-0">
            <ResponsiveContainer width="100%" height="100%" minWidth={0} initialDimension={{ width: 1, height: 1 }}>
              <AreaChart data={trend} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                <defs><linearGradient id="revenue-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#36a986" stopOpacity={0.35} /><stop offset="100%" stopColor="#36a986" stopOpacity={0.03} /></linearGradient></defs>
                <CartesianGrid vertical={false} stroke="#e7eeea" strokeDasharray="4 4" />
                <XAxis dataKey="month" tickLine={false} axisLine={false} minTickGap={18} tick={{ fontSize: 11 }} />
                <YAxis width={59} tickLine={false} axisLine={false} tickFormatter={(value: number) => shortUsd.format(value)} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(value) => [usd.format(Number(value)), "Revenue"]} />
                <Area type="monotone" dataKey="revenue" stroke="#24876c" strokeWidth={3} fill="url(#revenue-fill)" isAnimationActive={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>
      <Card aria-labelledby="therapy-title" className="min-w-0">
        <CardHeader><h2 id="therapy-title" className="text-lg font-semibold">Revenue by therapy</h2><p className="text-sm text-[#4d655e]">Net sales by therapeutic area · USD</p></CardHeader>
        <CardContent>
          <div className="h-64 min-w-0">
            <ResponsiveContainer width="100%" height="100%" minWidth={0} initialDimension={{ width: 1, height: 1 }}>
              <BarChart data={therapy} layout="vertical" margin={{ top: 5, right: 22, bottom: 0, left: 0 }}>
                <CartesianGrid horizontal={false} stroke="#e7eeea" strokeDasharray="4 4" />
                <XAxis type="number" tickLine={false} axisLine={false} tickFormatter={(value: number) => shortUsd.format(value)} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="name" width={94} tickLine={false} axisLine={false} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(value) => [usd.format(Number(value)), "Revenue"]} />
                <Bar dataKey="revenue" fill="#399a80" radius={[0, 5, 5, 0]} maxBarSize={22} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>
    </div>
    <Card id="portfolio" aria-labelledby="portfolio-title" className="scroll-mt-6">
      <CardHeader><h2 id="portfolio-title" className="text-lg font-semibold">Top products</h2><p className="text-sm text-[#4d655e]">Ranked by net revenue in the selected period</p></CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-left text-xs sm:text-sm" aria-labelledby="portfolio-title">
          <thead className="bg-[#f1f6f3] text-xs text-[#4d655e]">
            <tr><th scope="col" className="rounded-l-lg p-2 sm:p-3">Product</th><th scope="col" className="hidden p-3 sm:table-cell">Therapeutic area</th><th scope="col" className="p-2 text-right sm:p-3">Units</th><th scope="col" className="rounded-r-lg p-2 text-right sm:p-3">Net revenue</th></tr>
          </thead>
          <tbody>
            {data.products.map((product) => <tr key={product.sku} className="border-b border-[#e7eeea] last:border-none">
              <th scope="row" className="p-2 font-semibold sm:p-3">
                {product.name}
                <span className="block font-normal text-[#4d655e] sm:hidden">{product.therapy}</span>
              </th>
              <td className="hidden p-3 text-[#4d655e] sm:table-cell">{product.therapy}</td>
              <td className="p-2 text-right tabular-nums sm:p-3">{count.format(product.units)}</td>
              <td className="p-2 text-right font-semibold tabular-nums sm:p-3">{usd.format(Number(product.revenue))}</td>
            </tr>)}
          </tbody>
        </table>
      </CardContent>
    </Card>
  </>
}
