import type { ReactNode } from "react"
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { Filter, money, secondaryStyle } from "@/business/ui"

export const BASE = "/intelligence"
export const number = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 })
export const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 })
export const format = (value: number | null) => value == null ? "Unavailable" : number.format(value)
export const pct = (value: number | null) => value == null ? "Unavailable" : `${number.format(value)}%`

export function Heading({ title, children }: { title: string; children: ReactNode }) {
  return <header>
    <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">{title}</h1>
    <p className="mt-2 max-w-3xl text-sm text-[#4d655e]">{children}</p>
    <p className="mt-1 text-xs font-semibold text-[#4d655e]">Synthetic data for demonstration</p>
  </header>
}

export function Panel({ title, children }: { title: string; children: ReactNode }) {
  return <Card className="min-w-0"><CardHeader><h2 className="text-lg font-semibold">{title}</h2></CardHeader>
    <CardContent className="space-y-3">{children}</CardContent></Card>
}

export function Resource<T>({ result, label, retry, children }: {
  result?: { data?: T; error?: string }; label: string; retry: () => void; children: (data: T) => ReactNode
}) {
  if (!result) return <p role="status">Loading {label}…</p>
  if (result.error) return <div className="flex flex-wrap items-center gap-3" role="alert">
    <p>{result.error}</p><button className={secondaryStyle} onClick={retry}>Retry</button>
  </div>
  return result.data === undefined ? null : children(result.data)
}

export function CategoryFilter({ options, value, onChange }: {
  options: string[]; value: string; onChange: (value: string) => void
}) {
  return <Filter label="Category" value={value} onChange={onChange}
    options={[["", "All categories"], ...options.map((item): [string, string] => [item, item])]} />
}

export function url(path: string, values: Record<string, string>) {
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(values)) {
    if (value !== "") params.set(name, value)
  }
  return `${BASE}/${path}?${params}`
}

type ChartPoint = { label: string; value?: number; forecast?: number }

export function Chart({ points, unit, bars = false, projected = false }: {
  points: ChartPoint[]; unit: "USD" | "units" | "SKUs"; bars?: boolean; projected?: boolean
}) {
  if (!points.length) return <p role="status">No chart data available.</p>
  const axes = <>
    <CartesianGrid vertical={false} stroke="#e7eeea" strokeDasharray="4 4" />
    <XAxis dataKey="label" minTickGap={22} tick={{ fontSize: 11 }} />
    <YAxis width={52} tick={{ fontSize: 11 }} tickFormatter={(value: number) =>
      unit === "USD" ? `$${compact.format(value)}` : compact.format(value)} />
    <Tooltip formatter={(value, name) => [
      unit === "USD" ? money(value) : `${number.format(Number(value))} ${unit}`, name,
    ]} />
  </>
  return <div className="h-64 min-w-0">
    <ResponsiveContainer width="100%" height="100%" minWidth={0} initialDimension={{ width: 1, height: 1 }}>
      {bars ? <BarChart data={points} margin={{ right: 12 }}>
        {axes}<Bar dataKey="value" name={unit} fill="#399a80" radius={[4, 4, 0, 0]} isAnimationActive={false} />
      </BarChart> : <LineChart data={points} margin={{ right: 12 }}>
        {axes}<Line dataKey="value" name="Actual" stroke="#24876c" strokeWidth={2} dot={false} isAnimationActive={false} />
        {projected && <Line dataKey="forecast" name="Forecast" stroke="#3b5a9f" strokeWidth={2}
          strokeDasharray="5 4" dot={false} isAnimationActive={false} />}
      </LineChart>}
    </ResponsiveContainer>
  </div>
}

export function Pager({ page, size, total, setPage }: {
  page: number; size: number; total: number; setPage: (page: number) => void
}) {
  return <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-[#4d655e]">
    <span>{number.format(total)} records · Page {page} of {Math.max(1, Math.ceil(total / size))}</span>
    <div className="flex gap-2">
      <button className={secondaryStyle} disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
      <button className={secondaryStyle} disabled={page * size >= total} onClick={() => setPage(page + 1)}>Next</button>
    </div>
  </div>
}
