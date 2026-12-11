import { useState } from "react"
import { buttonStyle, inputStyle, secondaryStyle, DataTable, Filter, Metrics, useResource } from "@/business/ui"
import type { ForecastReport } from "./types"
import { CategoryFilter, Chart, Heading, Panel, Resource, format, pct, url } from "./ui"

function ForecastDetail({ data, horizon }: { data: ForecastReport; horizon: number }) {
  const [split, setSplit] = useState<"validation" | "test">("validation")
  const result = data.result
  const forecast = result?.forecasts.find((row) => row.horizon === horizon)
  if (!result || !forecast) return <p role="status">No saved forecast is available. See the README for offline training instructions and data requirements.</p>
  const last = result.history.at(-1)
  const points = [
    ...result.history.map((row) => ({ label: row.date, value: row.units,
      forecast: row.date === last?.date ? row.units : undefined })),
    ...forecast.points.map((row) => ({ label: row.date, value: undefined, forecast: row.units })),
  ]
  const rows = result.evaluation.filter((row) => row.horizon === horizon).map((row) => ({
    model: row.model, selected: row.model === forecast.model ? "Selected" : "",
    mae: format(row[split].mae), rmse: format(row[split].rmse),
    wape: pct(row[split].wape_pct), bias: pct(row[split].bias_pct),
  }))
  return <>
    {data.days_since_history !== null && data.days_since_history > 1 && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900" role="status">
      Forecast history is {data.days_since_history} days old. Retrain to update this outlook.</p>}
    <Metrics values={[
      [`${horizon}-day forecast units`, format(forecast.total_units)], ["Selected model", forecast.model],
      ["History through (UTC)", result.history_end],
    ]} />
    <Panel title="Daily retail demand">
      <p className="text-sm text-[#4d655e]">Solid green shows observed units. Dashed blue shows projected units.</p>
      <Chart points={points} unit="units" projected />
      <details><summary className="cursor-pointer text-sm font-semibold">Daily actual and forecast values</summary>
        <DataTable label="Daily demand values" identity="date" rows={points.map((row) => ({
          date: row.label, actual: row.value ?? null, forecast: row.value === undefined ? row.forecast ?? null : null,
        }))} columns={[{ key: "date", title: "UTC date" }, { key: "actual", title: "Actual units" }, { key: "forecast", title: "Forecast units" }]} />
      </details>
    </Panel>
    <Panel title="Model comparison">
      <Filter label="Evaluation split" value={split} onChange={(value) => setSplit(value === "test" ? "test" : "validation")}
        options={[["validation", "Validation"], ["test", "Held-out test"]]} />
      <p className="text-sm text-[#4d655e]">Selection uses lowest validation MAE for the chosen horizon. Positive bias means overforecasting.</p>
      <DataTable label="Forecast evaluation" identity="model" rows={rows} columns={[
        { key: "model", title: "Model" }, { key: "selected", title: "Selection" },
        { key: "mae", title: "MAE (units)" }, { key: "rmse", title: "RMSE (units)" },
        { key: "wape", title: "WAPE" }, { key: "bias", title: "Bias" },
      ]} />
      <dl className="grid gap-2 text-sm sm:grid-cols-3">
        {Object.entries(result.splits).map(([key, dates]) => <div key={key}>
          <dt className="font-semibold capitalize">{key}</dt><dd>{dates[0]} through {dates[1]}</dd>
        </div>)}
      </dl>
    </Panel>
  </>
}

export function Forecasts() {
  const [category, setCategory] = useState("")
  const [horizon, setHorizon] = useState("30")
  const [version, setVersion] = useState(0)
  // Keep the selector available while the requested series is loading.
  const portfolio = useResource<ForecastReport>(url("forecasts", {}), version)
  const selected = useResource<ForecastReport>(category ? url("forecasts", { category }) : null, version)
  return <>
    <Heading title="Demand Forecasting">Daily retail unit forecasts for the portfolio and eligible categories, calculated offline.</Heading>
    <div className="flex flex-wrap gap-3">
      <CategoryFilter options={portfolio?.data?.categories ?? []} value={category} onChange={setCategory} />
      <Filter label="Forecast horizon" value={horizon} onChange={setHorizon}
        options={[["7", "7 days"], ["30", "30 days"], ["90", "90 days"]]} />
    </div>
    <Resource result={category ? selected : portfolio} label="saved forecast" retry={() => setVersion(version + 1)}>
      {(data) => <ForecastDetail data={data} horizon={Number(horizon)} />}
    </Resource>
    <RollingForecast category={category} />
  </>
}


type Scores = { mae: number; rmse: number; wape_pct: number | null; bias_pct: number | null }
type RollingResult = { days_since_history: number | null; result: {
  history_end: string; model: string; adi: number; demand_size_cv_squared: number; total_units: number
  windows: { start: string; end: string; metrics: Record<string, Scores> }[]
  comparison: { model: string; validation: Scores; test: Scores }[]
  points: { date: string; units: number }[]
} | null }

function RollingForecast({ category }: { category: string }) {
  const [sku, setSku] = useState("")
  const [search, setSearch] = useState("")
  const [split, setSplit] = useState("test")
  const [version, setVersion] = useState(0)
  const result = useResource<RollingResult>(url("rolling-demand", sku ? { sku } : { category }), version)
  return <Panel title="Rolling-origin and SKU forecasts">
    <form aria-label="Find SKU forecast" className="flex flex-wrap items-end gap-2" onSubmit={(event) => {
      event.preventDefault(); setSku(search.trim().toUpperCase())
    }}>
      <label className="flex min-w-0 flex-col gap-1 text-sm">Medicine SKU
        <input className={inputStyle} value={search} maxLength={32} onChange={(event) => setSearch(event.target.value)} />
      </label>
      <button className={buttonStyle}>Find forecast</button>
      {sku && <button type="button" className={secondaryStyle} onClick={() => { setSearch(""); setSku("") }}>Clear SKU</button>}
    </form>
    <Resource result={result} label="rolling-origin forecast" retry={() => setVersion(version + 1)}>{(data) => {
      const forecast = data.result
      if (!forecast) return <p role="status">No rolling-origin forecast is available for {sku || category || "the portfolio"}.</p>
      const selectedWindow = Number(split)
      const rows = forecast.comparison.map((item) => {
        const scores = split === "test" ? item.test : split === "validation" ? item.validation : forecast.windows[selectedWindow].metrics[item.model]
        return {
          model: item.model, selected: item.model === forecast.model ? "Selected" : "",
          mae: format(scores.mae), rmse: format(scores.rmse), wape: pct(scores.wape_pct), bias: pct(scores.bias_pct),
        }
      })
      return <>
        {data.days_since_history !== null && data.days_since_history > 1 &&
          <p role="status" className="text-sm text-amber-800">Saved forecast history ends {forecast.history_end} UTC.</p>}
        <Metrics values={[
          ["30-day forecast units", format(forecast.total_units)],
          ["Selected model", forecast.model], ["Mean interval (days)", format(forecast.adi)],
          ["Demand-size CV²", format(forecast.demand_size_cv_squared)],
        ]} />
        <Chart points={forecast.points.map((point) => ({ label: point.date, forecast: point.units }))} unit="units" projected />
        <Filter label="Rolling evaluation window" value={split} onChange={setSplit} options={[
          ["validation", "Selection windows combined"], ["test", "Held-out test"],
          ...forecast.windows.map((window, index): [string, string] => [String(index), window.start + " through " + window.end]),
        ]} />
        <DataTable label="Rolling-origin model comparison" identity="model" rows={rows} columns={[
          { key: "model", title: "Model" }, { key: "selected", title: "Selection" },
          { key: "mae", title: "MAE (units)" }, { key: "rmse", title: "RMSE (units)" },
          { key: "wape", title: "WAPE" }, { key: "bias", title: "Bias" },
        ]} />
      </>
    }}</Resource>
  </Panel>
}
