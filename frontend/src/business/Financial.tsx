import { useState } from "react"
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { Card, CardContent } from "@/components/ui/card"
import { DataTable, Filter, Metrics, Search, money, secondaryStyle, useResource, type Row } from "@/business/ui"
import { Dates, labelColumns, panel, Section, State, useDates } from "./CommerceUI"

type Financials = { summary: Row; monthly: Row[]; products: Row[]; categories: Row[] }
const summaries: [string, string][] = [
  ["revenue", "Net revenue"], ["cogs", "Cost of goods sold"], ["gross_profit", "Gross profit"],
  ["gross_margin", "Gross margin"], ["purchase_expenditure", "Purchase expenditure"],
  ["inventory_valuation", "Current inventory valuation"], ["expiry_losses", "Expiry disposal losses"],
  ["returns", "Sales return impact"], ["quarantine_valuation", "Quarantine valuation"],
  ["quarantine_disposal_cost", "Quarantine disposal cost"],
]
const groups = [["monthly", "Monthly"], ["products", "Product"], ["categories", "Category"]] as const

function show(value: Row[string] | undefined, percent = false) {
  if (value === null || value === undefined) return "Unavailable"
  return percent ? Number(value).toFixed(2) + "%" : money(value)
}

export default function Financial() {
  const dates = useDates()
  const [group, setGroup] = useState<"monthly" | "products" | "categories">("monthly")
  const [query, setQuery] = useState("")
  const [page, setPage] = useState(1)
  const result = useResource<Financials>("/commerce/financials?" + new URLSearchParams(dates.params))
  return <Section title="Financial Analytics" description="Retail activity in USD. Dates apply to transactions. Inventory valuation is current.">
    <div className="flex flex-wrap items-end gap-3"><Dates dates={{
      ...dates,
      setStart: (value) => { dates.setStart(value); setPage(1) },
      setEnd: (value) => { dates.setEnd(value); setPage(1) },
    }} /></div>
    <State result={result}>{(data) => {
      const filtered = data[group].filter((row) => String(row.group).toLowerCase().includes(query.trim().toLowerCase()))
      const monthly = data.monthly.map((row) => ({ month: row.group, revenue: Number(row.revenue) }))
      return <>
        <Metrics values={summaries.map(([key, label]) => [label, show(data.summary[key], key === "gross_margin")])} />
        <p className="text-sm text-[#4d655e]">{data.summary.unknown_cost_events} retail events and {data.summary.inventory_unknown_cost_units} on-hand units lack attributable cost.</p>
        {monthly.length > 0 && <Card><CardContent className={panel}>
          <h2 className="font-semibold">Monthly retail revenue</h2>
          <div className="h-64 min-w-0">
            <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 1, height: 1 }}>
              <BarChart data={monthly} accessibilityLayer>
                <CartesianGrid vertical={false} stroke="#e7eeea" />
                <XAxis dataKey="month" minTickGap={20} />
                <YAxis tickFormatter={(value: number) => Intl.NumberFormat("en", { notation: "compact" }).format(value)} />
                <Tooltip formatter={(value) => [money(value), "Net revenue"]} />
                <Bar dataKey="revenue" fill="#277c66" isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </CardContent></Card>}
        <div className="flex flex-wrap items-end gap-3">
          <Filter label="Profitability grouping" value={group} onChange={(value) => {
            const match = groups.find(([key]) => key === value)
            if (match) setGroup(match[0])
            setPage(1)
          }} options={groups} />
          <Search value={query} onChange={(value) => { setQuery(value); setPage(1) }} />
        </div>
        <DataTable label="Profitability breakdown" rows={filtered.slice((page - 1) * 20, page * 20)} identity="group" columns={[
          ...labelColumns(["group", "Period, SKU or category"], ["units", "Net units"]),
          ...summaries.filter(([key]) => (group === "monthly" ? !["inventory_valuation", "quarantine_valuation", "quarantine_disposal_cost"].includes(key) : ["revenue", "cogs", "gross_profit", "gross_margin", "returns"].includes(key)))
            .map(([key, title]) => ({ key, title, render: (row: Row) => show(row[key], key === "gross_margin") })),
        ]} />
        {filtered.length > 20 && <div className="flex items-center gap-2">
          <button className={secondaryStyle} disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
          <span>Page {page} of {Math.ceil(filtered.length / 20)}</span>
          <button className={secondaryStyle} disabled={page * 20 >= filtered.length} onClick={() => setPage(page + 1)}>Next</button>
        </div>}
      </>
    }}</State>
  </Section>
}
