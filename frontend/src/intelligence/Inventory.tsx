import { DataTable, Filter, Metrics, Search, money, useListing, useResource } from "@/business/ui"
import type { StockReport, StockRow } from "./types"
import { BASE, CategoryFilter, Chart, Heading, Pager, Panel, Resource, format, url } from "./ui"
import { useState } from "react"

const flags = [
  ["shortage", "Shortage"], ["excess", "Excess"], ["dead_stock", "Dead stock"],
  ["near_expiry", "Near expiry"], ["expired", "Expired"],
] satisfies [string, string][]

function StockDetails({ row }: { row: StockRow }) {
  return <details className="min-w-32">
    <summary className="cursor-pointer font-semibold text-[#226451]" aria-label={`Stock policy for ${row.sku}`}>Stock policy</summary>
    <dl className="mt-2 space-y-1 text-xs">
      {([
        ["Category", row.category], ["365-day revenue", money(row.revenue_365d)],
        ["Days of cover", format(row.days_cover)], ["Mean daily units", format(row.daily_units)],
        ["Daily units standard deviation", format(row.daily_stddev)], ["Demand CV", format(row.demand_cv)],
        ["Supplier lead days", format(row.lead_days)], ["Inbound units within lead time", format(row.inbound_units)],
        ["Inventory position", format(row.inventory_position)],
        ["Safety stock", format(row.safety_stock)], ["Order-up-to units", format(row.order_target)],
        ["90-day average physical units", format(row.average_physical_90d)],
        ["Near-expiry units", format(row.near_expiry)], ["Expired units", format(row.expired)],
        ["Expired on-hand value", money(row.expired_replacement_value)],
        ["Expired disposed units", format(row.expired_disposed_units)],
        ["Costed expired disposed units", format(row.costed_disposed_units)],
        ["Costed expired disposal value", row.expired_disposal_cost === null ? "Unavailable" : money(row.expired_disposal_cost)],
      ]).map(([key, value]) => <div key={key}><dt className="font-semibold">{key}</dt><dd>{value}</dd></div>)}
    </dl>
  </details>
}

export function Inventory() {
  const listing = useListing()
  const [category, setCategory] = useState("")
  const [status, setStatus] = useState("all")
  const [abc, setAbc] = useState("")
  const [xyz, setXyz] = useState("")
  const categories = useResource<string[]>(`${BASE}/categories`, listing.version)
  const result = useResource<StockReport>(url("inventory", {
    category, status, abc, xyz, q: listing.q, page: String(listing.page),
  }), listing.version)
  const filter = (setter: (value: string) => void) => (value: string) => { setter(value); listing.setPage(1) }
  return <>
    <Heading title="Inventory Intelligence">Inventory health and purchase planning for active medicines at the demo location.</Heading>
    <div className="flex flex-wrap items-end gap-3">
      <Search value={listing.q} onChange={listing.search} />
      <Resource result={categories} label="categories" retry={listing.refresh}>{(options) =>
        <CategoryFilter options={options} value={category} onChange={filter(setCategory)} />}
      </Resource>
      <Filter label="Inventory status" value={status} onChange={filter(setStatus)} options={[["all", "All statuses"], ...flags]} />
      <Filter label="ABC class" value={abc} onChange={filter(setAbc)} options={[["", "All"], ["A", "A"], ["B", "B"], ["C", "C"]]} />
      <Filter label="XYZ class" value={xyz} onChange={filter(setXyz)}
        options={[["", "All"], ["X", "X"], ["Y", "Y"], ["Z", "Z"], ["unclassified", "Unclassified"]]} />
    </div>
    <Resource result={result} label="inventory intelligence" retry={listing.refresh}>{(data) => <>
      <p className="text-sm text-[#4d655e]">Snapshot as of {data.as_of} UTC. Counts reflect category, search and class filters.</p>
      <Metrics values={[
        ["Expired on-hand value", money(data.expired_replacement_value)],
        ["Costed expiry disposals", data.expired_disposal_cost === null ? "Unavailable" : money(data.expired_disposal_cost)],
        ["At-risk SKUs", format(data.counts.shortage)], ["Near-expiry SKUs", format(data.counts.near_expiry)],
      ]} />
      <Panel title="Inventory health">
        <Chart unit="SKUs" bars points={flags.map(([key, label]) => ({ label, value: data.counts[key] }))} />
        <details><summary className="cursor-pointer text-sm font-semibold">Health counts and loss coverage</summary>
          <ul className="space-y-1 text-sm">{flags.map(([key, label]) => <li key={key}>{label} · {format(data.counts[key])} SKUs</li>)}</ul>
          <p className="mt-2 text-sm text-[#4d655e]">{format(data.costed_disposed_units)} of {format(data.expired_disposed_units)} expired disposed units have attributable receipt costs over the latest 365 complete days. On-hand expired value uses current catalog cost.</p>
        </details>
      </Panel>
      <Panel title="Medicine stock policy">
        <p className="text-sm text-[#4d655e]">Uses 90 complete days of sales, configured supplier lead times with a 14-day fallback, and a 30-day review cycle. Planned inbound units affect purchase quantities. Turnover uses recorded stock movements and average physical inventory.</p>
        <DataTable label="Inventory intelligence" identity="sku" rows={data.items} columns={[
          { key: "name", title: "Medicine", render: (row) => <><span className="block font-semibold">{row.name}</span><span className="text-xs">{row.sku}</span></> },
          { key: "class", title: "ABC / XYZ", render: (row) => `${row.abc} / ${row.xyz ?? "—"}` },
          { key: "eligible", title: "Sellable units", render: (row) => format(Number(row.eligible)) },
          { key: "turnover_90d", title: "90-day turnover", render: (row) => format(row.turnover_90d as number | null) },
          { key: "reorder_point", title: "Reorder point", render: (row) => format(row.reorder_point as number | null) },
          { key: "purchase_units", title: "Suggested units", render: (row) => format(row.purchase_units as number | null) },
        ]} actions={(row) => <StockDetails row={row} />} />
        <Pager {...data} setPage={listing.setPage} />
      </Panel>
    </>}</Resource>
  </>
}
