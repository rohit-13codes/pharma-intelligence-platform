import { useState } from "react"
import { DataTable, Filter, Metrics, money, secondaryStyle, useResource } from "@/business/ui"
import type { Quality, RankedMedicine, SalesReport } from "./types"
import { BASE, CategoryFilter, Chart, Heading, Panel, Resource, format, number, pct, url } from "./ui"

const labels: Record<string, string> = {
  reference: "Sale reference", sold_on: "Sale date", sku: "SKU", name: "Medicine",
  category: "Category", quantity: "Quantity", unit_price: "Sale price", cost: "Attributable unit cost",
}
const stats: Record<string, string> = {
  count: "Observations", mean: "Mean", std: "Sample standard deviation", min: "Minimum",
  "25%": "25th percentile", "50%": "Median", "75%": "75th percentile", max: "Maximum",
}
const weekday = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
const month = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

function Ranking({ title, rows, inspect }: {
  title: string; rows: RankedMedicine[]; inspect: (sku: string) => void
}) {
  return <Panel title={title}>
    <DataTable label={title} identity="sku" rows={rows} columns={[
      { key: "name", title: "Medicine" }, { key: "sku", title: "SKU" },
      { key: "units", title: "Units", render: (row) => format(Number(row.units)) },
      { key: "revenue", title: "Revenue", render: (row) => money(row.revenue) },
    ]} actions={(row) => <button className={secondaryStyle} onClick={() => inspect(row.sku)}
      aria-label={`Filter by ${row.name}`}>Filter</button>} />
  </Panel>
}

function SalesDetail({ data, inspect }: { data: SalesReport; inspect: (sku: string) => void }) {
  const [metric, setMetric] = useState("revenue")
  const totals = data.totals
  const revenue = metric === "revenue"
  return <>
    <p className="text-sm text-[#4d655e]">Reporting window · {data.start} through {data.end}
      {data.first_full_month && data.start < data.first_full_month && ` · Full retail history starts ${data.first_full_month}`}</p>
    <Metrics values={[
      ["Retail sales revenue", money(totals.revenue)], ["Units sold", format(totals.units)],
      ["Costed gross margin", pct(totals.known_margin_pct)],
      ["Costed revenue", money(totals.costed_revenue)],
    ]} />
    <p className="text-sm text-[#4d655e]">{format(totals.costed_lines)} of {format(totals.lines)} sales lines have attributable receipt costs.
      {totals.known_gross_profit !== null && ` Gross profit on covered sales is ${money(totals.known_gross_profit)}.`}</p>
    {!totals.lines && <p role="status">No retail sales match these filters and dates.</p>}
    {totals.lines > 0 && <>
      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title="Monthly sales trend">
          <Filter label="Trend metric" value={metric} onChange={setMetric}
            options={[["revenue", "Revenue (USD)"], ["units", "Units sold"]]} />
          <Chart unit={revenue ? "USD" : "units"} points={data.trend.map((row) => ({
            label: row.period, value: revenue ? Number(row.revenue) : row.units,
          }))} />
          <details><summary className="cursor-pointer text-sm font-semibold">Monthly values and growth</summary>
            <DataTable label="Monthly growth" rows={data.trend} identity="period" columns={[
              { key: "period", title: "UTC month" }, { key: "units", title: "Units" },
              { key: "revenue", title: "Revenue", render: (row) => money(row.revenue) },
              { key: "mom_pct", title: "MoM", render: (row) => pct(row.mom_pct as number | null) },
              { key: "yoy_pct", title: "YoY", render: (row) => pct(row.yoy_pct as number | null) },
            ]} />
          </details>
        </Panel>
        <Panel title="Category performance">
          <Chart unit="USD" bars points={data.categories.map((row) => ({ label: row.category, value: Number(row.revenue) }))} />
          <details><summary className="cursor-pointer text-sm font-semibold">Category values and margins</summary>
            <DataTable label="Sales by category" rows={data.categories} identity="category" columns={[
              { key: "category", title: "Category" }, { key: "units", title: "Units" },
              { key: "revenue", title: "Revenue", render: (row) => money(row.revenue) },
              { key: "known_margin_pct", title: "Covered margin", render: (row) => pct(row.known_margin_pct as number | null) },
              { key: "costed_revenue", title: "Covered revenue", render: (row) => money(row.costed_revenue) },
            ]} />
          </details>
        </Panel>
      </div>
      <Panel title="Complete calendar years">
        <DataTable label="Annual growth" rows={data.yearly} identity="period" columns={[
          { key: "period", title: "UTC year" }, { key: "revenue", title: "Revenue", render: (row) => money(row.revenue) },
          { key: "yoy_pct", title: "YoY", render: (row) => pct(row.yoy_pct as number | null) },
        ]} />
        <p className="text-sm text-[#4d655e]">Years intersect the reporting window. Growth requires coverage in both comparable periods and positive prior revenue.</p>
      </Panel>
    </>}
    <div className="grid gap-5 xl:grid-cols-2">
      <Ranking title="Top-selling medicines" rows={data.top} inspect={inspect} />
      <Ranking title="Slow-moving medicines" rows={data.slow} inspect={inspect} />
    </div>
  </>
}

function QualityDetail({ data }: { data: Quality }) {
  const [season, setSeason] = useState("weekday")
  const patterns = data.seasonality.filter((row) => row.dimension === season).map((row) => ({
    label: season === "weekday" ? weekday[row.period] : month[row.period - 1],
    value: row.mean_units, days: row.days,
  }))
  if (!data.lines) return <p role="status">No history is available for this category.</p>
  return <>
    <Panel title="Retail data quality">
      <Metrics values={[
        ["Analyzed sales lines", format(data.lines)], ["Duplicate references", format(data.duplicate_references)],
        ["Repeated sale attributes", format(data.matching_sale_attributes)], ["Quantity outliers", format(data.quantity_outliers)],
      ]} />
      <p className="text-sm text-[#4d655e]">Repeated attributes can occur on separate sales. Outliers use 1.5 × IQR fences.
        History has {format(data.zero_sales_days)} zero-sale days.</p>
      <details><summary className="cursor-pointer text-sm font-semibold">Missing values and descriptive statistics</summary>
        <DataTable label="Missing values" identity="field" rows={Object.entries(data.missing).map(([key, missing]) => ({
          field: labels[key] ?? key, missing,
        }))} columns={[{ key: "field", title: "Field" }, { key: "missing", title: "Missing" }]} />
        <DataTable label="Outlier diagnostics" identity="series" rows={[
          { series: "Units per line", count: data.quantity_outliers, lower: format(data.quantity_iqr_lower), upper: format(data.quantity_iqr_upper) },
          { series: "Sale price (USD)", count: data.price_outliers, lower: format(data.price_iqr_lower), upper: format(data.price_iqr_upper) },
          { series: "Daily units", count: data.daily_outliers, lower: format(data.daily_iqr_lower), upper: format(data.daily_iqr_upper) },
        ]} columns={[{ key: "series", title: "Series" }, { key: "count", title: "Outliers" },
          { key: "lower", title: "Lower fence" }, { key: "upper", title: "Upper fence" }]} />
        <DataTable label="Descriptive statistics" identity="statistic"
          rows={Object.entries(data.quantity_summary).map(([key, units]) => ({
            statistic: stats[key] ?? key, units: number.format(units),
            price: data.price_summary[key] == null ? null : key === "count" ? number.format(data.price_summary[key]) : money(data.price_summary[key]),
            daily: format(data.daily_units_summary[key]),
          }))} columns={[
            { key: "statistic", title: "Statistic" }, { key: "units", title: "Units per line" },
            { key: "price", title: "Sale price (USD)" }, { key: "daily", title: "Daily units" },
          ]} />
      </details>
    </Panel>
    <Panel title="Seasonal demand patterns">
      <p className="text-sm text-[#4d655e]">Mean daily units from {data.sales_start ?? "unavailable"} through {data.sales_end ?? "unavailable"}.</p>
      <Filter label="Seasonal grouping" value={season} onChange={setSeason}
        options={[["weekday", "Day of week"], ["month", "Month of year"]]} />
      <Chart unit="units" bars points={patterns} />
      <details><summary className="cursor-pointer text-sm font-semibold">Seasonal values</summary>
        <DataTable label="Seasonal demand values" rows={patterns} identity="label"
          columns={[{ key: "label", title: "Period" }, { key: "value", title: "Mean daily units" }, { key: "days", title: "Observed days" }]} />
      </details>
    </Panel>
  </>
}

export function Analytics() {
  const [months, setMonths] = useState("12")
  const [category, setCategory] = useState("")
  const [sku, setSku] = useState("")
  const [version, retry] = useState(0)
  const categories = useResource<string[]>(`${BASE}/categories`, version)
  const sales = useResource<SalesReport>(url("analytics", { months, category, sku }), version)
  const quality = useResource<Quality>(url("quality", { category }), version)
  const refresh = () => retry((previous) => previous + 1)
  const inspect = (value: string) => {
    setSku(value)
    document.getElementById("retail-filters")?.focus()
  }
  return <>
    <Heading title="Advanced Analytics">Retail revenue, sales volume, margins and historical demand. The commercial overview has its own reporting stream.</Heading>
    <div id="retail-filters" tabIndex={-1} className="flex flex-wrap items-end gap-3">
      <Resource result={categories} label="categories" retry={refresh}>{(options) =>
        <CategoryFilter options={options} value={category} onChange={(value) => { setCategory(value); setSku("") }} />}
      </Resource>
      <Filter label="Reporting period" value={months} onChange={setMonths} options={[
        ["3", "Latest 3 months"], ["6", "Latest 6 months"], ["12", "Latest 12 months"], ["24", "Latest 24 months"],
      ]} />
      {sku && <button className={secondaryStyle} onClick={() => setSku("")}>Clear SKU filter ({sku})</button>}
    </div>
    <Resource result={sales} label="retail analytics" retry={refresh}>{(data) => <SalesDetail data={data} inspect={inspect} />}</Resource>
    <Resource result={quality} label="data quality" retry={refresh}>{(data) => <QualityDetail data={data} />}</Resource>
  </>
}
