import { useState } from "react"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { Filter, Search, useListing, useResource } from "@/business/ui"
import type { InsightsReport } from "./types"
import { BASE, CategoryFilter, Heading, Pager, Resource, format, url } from "./ui"

const kinds = ["All", "Replenishment", "Shortage", "Excess stock", "Dead stock", "Near expiry", "Demand increase"]

export function Insights() {
  const listing = useListing()
  const [category, setCategory] = useState("")
  const [kind, setKind] = useState("All")
  const [leadDays, setLeadDays] = useState("14")
  const [priority, setPriority] = useState("All")
  const categories = useResource<string[]>(`${BASE}/categories`, listing.version)
  const result = useResource<InsightsReport>(url("insights", {
    category, kind, priority, lead_days: leadDays, q: listing.q, page: String(listing.page),
  }), listing.version)
  const filter = (setter: (value: string) => void) => (value: string) => { setter(value); listing.setPage(1) }
  return <>
    <Heading title="Business Insights">Review evidence and assumptions for replenishment, stock exposure and demand changes before acting.</Heading>
    <div className="flex flex-wrap items-end gap-3">
      <Search value={listing.q} onChange={listing.search} />
      <Resource result={categories} label="categories" retry={listing.refresh}>{(options) =>
        <CategoryFilter options={options} value={category} onChange={filter(setCategory)} />}
      </Resource>
      <Filter label="Insight type" value={kind} onChange={filter(setKind)} options={kinds.map((key) => [key,
        `${key === "All" ? "All types" : key}${result?.data?.counts[key] === undefined ? "" : ` (${result.data.counts[key]})`}`])} />
      <Filter label="Fallback supplier lead time" value={leadDays} onChange={filter(setLeadDays)}
        options={["7", "14", "21", "30", "60"].map((days) => [days, days + " days"])} />
      <Filter label="Priority" value={priority} onChange={filter(setPriority)} options={[["All", "All priorities"], ["High", "High"], ["Medium", "Medium"]]} />
    </div>
    <Resource result={result} label="business insights" retry={listing.refresh}>{(data) => <>
      <p className="text-sm text-[#4d655e]">Reviewed against the {data.as_of} UTC inventory snapshot.
        {!data.current_forecast && " Demand increase signals require a current saved forecast."}</p>
      {!data.items.length && <p role="status">No recommendations match these filters.</p>}
      <ul className="grid gap-4 xl:grid-cols-2" aria-label="Recommendations">
        {data.items.map((item) => <li key={item.id}>
          <Card className="h-full">
            <CardHeader>
              <p className={`text-xs font-semibold ${item.priority === "High" ? "text-red-800" : "text-[#226451]"}`}>{item.priority} priority · {item.kind}</p>
              <h2 className="text-lg font-semibold">{item.name}</h2>
              <p className="text-xs text-[#4d655e]">{item.sku ? `${item.sku} · ` : ""}{item.category}</p>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <p>{item.reason}</p>
              {item.purchase_units !== null && <p className="font-semibold">{format(item.purchase_units)} suggested purchase units</p>}
              <dl className="space-y-2">
                <div><dt className="font-semibold">Calculation</dt><dd>{item.calculation}</dd></div>
                <div><dt className="font-semibold">Limitations</dt><dd className="text-[#4d655e]">{item.limitations}</dd></div>
              </dl>
            </CardContent>
          </Card>
        </li>)}
      </ul>
      <Pager {...data} setPage={listing.setPage} />
    </>}</Resource>
  </>
}
