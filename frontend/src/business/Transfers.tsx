import { apiFetch } from "@/lib/session"
import { useState, type FormEvent } from "react"
import { Card, CardContent } from "@/components/ui/card"
import { buttonStyle, DataTable, Filter, inputStyle, Listing, request, secondaryStyle,
  useListing, useResource, type Page, type Row } from "@/business/ui"
import { ActionError, Dates, Field, labelColumns, panel, Section, State, useAction, useDates } from "./CommerceUI"

const reports = [
  ["daily-sales", "Daily sales"], ["monthly-sales", "Monthly sales"], ["inventory", "Inventory"],
  ["low-stock", "Low stock"], ["expiry", "Expiry"], ["supplier-performance", "Supplier performance"],
  ["purchase-orders", "Purchase orders"], ["financial", "Financial performance"],
  ["forecast", "Demand forecasting"], ["recommendations", "Business recommendations"],
] as const
const datedReports = new Set(["daily-sales", "monthly-sales", "supplier-performance", "purchase-orders", "financial"])
const datasets = [
  ["medicines", "Medicines"], ["suppliers", "Suppliers"], ["sales", "Historical sales"],
  ["batches", "Inventory batches"], ["purchases", "Purchase receipts"],
] as const

export function Reports() {
  const [report, setReport] = useState("daily-sales")
  const [forecastSku, setForecastSku] = useState("")
  const dates = useDates()
  const action = useAction()
  const [notice, setNotice] = useState("")
  async function download(format: string) {
    setNotice("")
    const params = new URLSearchParams({ fmt: format, ...(datedReports.has(report) ? dates.params : {}) })
    if (report === "forecast" && forecastSku.trim()) params.set("sku", forecastSku.trim().toUpperCase())
    const response = await apiFetch("/api/reports/" + report + "?" + params)
    if (!response.ok) {
      const error = await response.json().catch(() => null)
      throw new Error(typeof error?.detail === "string" ? error.detail : "The report could not be generated.")
    }
    const url = URL.createObjectURL(await response.blob())
    const link = document.createElement("a")
    link.href = url
    link.download = "piap-" + report + "." + format
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    setNotice("Report downloaded.")
  }
  return <Section title="Reports and Exports" description="Download reports with UTC generation time, filters, totals, and a synthetic-data notice.">
    <Card><CardContent className={panel}>
      <div className="flex flex-wrap items-end gap-3">
        <Filter label="Report" value={report} onChange={(value) => { setReport(value); setNotice("") }} options={reports} />
        {datedReports.has(report) && <Dates dates={dates} />}
        {report === "forecast" && <Field label="Medicine SKU (optional)"><input className={inputStyle} maxLength={32}
          value={forecastSku} onChange={(event) => setForecastSku(event.target.value)} /></Field>}
      </div>
      <div className="flex flex-wrap gap-2">
        <button className={buttonStyle} disabled={action.busy} onClick={() => void action.run(() => download("csv"))}>Download CSV</button>
        <button className={secondaryStyle} disabled={action.busy} onClick={() => void action.run(() => download("xlsx"))}>Download Excel</button>
        <button className={secondaryStyle} disabled={action.busy} onClick={() => void action.run(() => download("pdf"))}>Download PDF</button>
      </div>
      {action.busy && <p role="status">Generating report…</p>}
      {notice && <p role="status">{notice}</p>}
      <ActionError error={action.error} />
    </CardContent></Card>
  </Section>
}

type ImportResult = { inserted: number; duplicates: number; replayed: boolean; preview: Row[] }
type ImportSpec = { name: string; required: boolean }[]

export function DataImport() {
  const [dataset, setDataset] = useState("medicines")
  const [file, setFile] = useState<File>()
  const [mappings, setMappings] = useState<Record<string, string>>({})
  const [preview, setPreview] = useState<ImportResult>()
  const [summary, setSummary] = useState("")
  const listing = useListing()
  const action = useAction()
  const spec = useResource<ImportSpec>("/imports/columns/" + dataset)
  const history = useResource<Page>(listing.url("/imports"), listing.version)
  async function upload(commit: boolean) {
    if (!file) return
    if (file.size > 2 * 1024 * 1024) throw new Error("Maximum upload size is 2 MiB.")
    const form = new FormData()
    form.set("file", file)
    form.set("mapping", JSON.stringify(Object.fromEntries(Object.entries(mappings).filter(([, value]) => value.trim())
      .map(([field, value]) => [field, value.trim()]))))
    form.set("commit", String(commit))
    const response = await request<ImportResult>("/imports/" + dataset, { method: "POST", body: form })
    if (commit) {
      setPreview(undefined)
      setSummary(response.replayed ? "This data was already imported." : `${response.inserted} added, ${response.duplicates} unchanged.`)
      listing.refresh()
    } else {
      setSummary("")
      setPreview(response)
    }
  }
  function validate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPreview(undefined)
    void action.run(() => upload(false))
  }
  const rows = preview?.preview.map((row, index) => ({ ...row, previewRow: index })) ?? []
  return <Section title="Data Import" description="Upload a UTF-8 CSV or single-sheet Excel workbook up to 2 MiB. Preview before committing.">
    <Card><CardContent className={panel}>
      <form aria-label="Import file" className="space-y-3" onSubmit={validate}>
        <fieldset className="space-y-3" disabled={action.busy}>
          <Filter label="Dataset" value={dataset} options={datasets} onChange={(value) => {
            setDataset(value); setMappings({}); setPreview(undefined); setSummary("")
          }} />
          <div className="flex flex-wrap gap-2">
            <a className={secondaryStyle} href={"/api/imports/templates/" + dataset}>CSV template</a>
            <a className={secondaryStyle} href={"/api/imports/templates/" + dataset + "?fmt=xlsx"}>Excel template</a>
          </div>
          <Field label="Import file"><input className={inputStyle} type="file" accept=".csv,.xlsx" required
            onChange={(e) => { setFile(e.target.files?.[0]); setPreview(undefined); setSummary("") }} /></Field>
          <details>
            <summary className="cursor-pointer font-medium">Map source column names</summary>
            <State result={spec}>{(columns) => <div className="mt-2 grid gap-2 sm:grid-cols-2">
              {columns.map(({ name, required }) => <Field key={name} label={name + (required ? " (required)" : "")}>
                <input className={inputStyle} value={mappings[name] ?? ""} placeholder={name} maxLength={100}
                  onChange={(e) => {
                    const value = e.target.value
                    setMappings((old) => ({ ...old, [name]: value })); setPreview(undefined)
                  }} />
              </Field>)}
            </div>}</State>
          </details>
          <button className={buttonStyle} disabled={!file}>{action.busy ? "Working…" : "Validate and preview"}</button>
        </fieldset>
      </form>
      <ActionError error={action.error} />
      {summary && <p role="status">{summary}</p>}
      {preview && <div className="space-y-3">
        <h2 className="font-semibold">Import preview</h2>
        <p role="status">{preview.replayed ? "This import already exists." : `${preview.inserted} to add, ${preview.duplicates} unchanged. Showing up to 20 rows.`}</p>
        {rows.length > 0 && <DataTable label="Import preview" rows={rows} identity="previewRow" columns={
          Object.keys(preview.preview[0]).map((key) => ({ key, title: key }))} />}
        {!preview.replayed && <button className={buttonStyle} disabled={action.busy} onClick={() => void action.run(() => upload(true))}>Confirm import</button>}
      </div>}
    </CardContent></Card>
    <Listing result={history} label="Import history" identity="key" columns={[
      ...labelColumns(["dataset", "Dataset"], ["inserted", "Added"], ["duplicates", "Unchanged"]),
      { key: "imported_at", title: "Imported UTC", render: (row) => new Date(String(row.imported_at)).toISOString() },
    ]}
      page={listing.page} onPage={listing.setPage} retry={listing.refresh} />
  </Section>
}
