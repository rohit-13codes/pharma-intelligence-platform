import { useState, type JSX } from "react"
import { useSession } from "@/AuthShell"
import { Card, CardContent } from "@/components/ui/card"
import {
  buttonStyle, DataTable, EditForm, Filter, Listing, Metrics, money, save, Search, secondaryStyle,
  useListing, useResource, type Column, type Field, type Page, type Row,
} from "./ui"

const codePattern = "[A-Z0-9][A-Z0-9._\\-]*"
const sku: Field = { key: "sku", label: "Medicine SKU", pattern: codePattern, maxLength: 32 }
const batchNumber: Field = { key: "batch_number", label: "Batch number", pattern: codePattern, maxLength: 40 }
const supplierCode: Field = { key: "supplier_code", label: "Supplier code", pattern: codePattern, maxLength: 32 }
const units: Field = { key: "quantity", label: "Quantity", type: "number", min: "1", step: "1" }
const price: Field = { key: "unit_price", label: "Receipt unit cost (USD)", type: "number", min: "0", step: "0.01" }
const moneyColumn = (key: string, title: string): Column => ({ key, title, render: (row) => money(row[key]) })
const itemColumns = [{ key: "sku", title: "SKU" }, { key: "name", title: "Medicine" }]
const movementColumns = [
  { key: "occurred_at", title: "Date", render: (row: Row) => String(row.occurred_at).slice(0, 10) },
  ...itemColumns, { key: "batch_number", title: "Batch" }, { key: "kind", title: "Type" },
  { key: "quantity", title: "Units" }, moneyColumn("unit_price", "Unit price"),
  { key: "supplier_code", title: "Supplier code" },
]
const batchColumns = [
  { key: "batch_number", title: "Batch" }, ...itemColumns,
  { key: "manufactured_on", title: "Manufactured" }, { key: "expires_on", title: "Expires" },
  { key: "quantity", title: "On hand" },
]
const medicineFields: Field[] = [
  { key: "name", label: "Medicine name", maxLength: 100 }, { key: "generic_name", label: "Generic name", maxLength: 100 },
  { key: "brand", label: "Brand", maxLength: 100 }, { key: "category", label: "Category", maxLength: 80 },
  { key: "manufacturer", label: "Manufacturer", maxLength: 100 },
  { ...price, key: "purchase_price", label: "Purchase price (USD)" },
  { ...price, key: "selling_price", label: "Selling price (USD)" },
  { ...units, key: "reorder_level", label: "Reorder level", min: "0" },
]
const supplierFields: Field[] = [
  { key: "name", label: "Supplier name", maxLength: 100 }, { key: "contact_name", label: "Contact name", maxLength: 100 },
  { key: "email", label: "Email", type: "email", maxLength: 150 },
  { key: "phone", label: "Phone", type: "tel", maxLength: 40 },
  { key: "address", label: "Address", maxLength: 200 },
]

function Heading({ title, description }: { title: string; description: string }) {
  return <header><h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">{title}</h1>
    <p className="mt-2 text-sm text-[#4d655e]">{description}</p></header>
}

function Feedback({ message, error }: { message: string; error?: boolean }) {
  return message && <p role={error ? "alert" : "status"} className={error ? "text-sm text-red-700" : "text-sm font-medium text-[#226451]"}>{message}</p>
}

function Details({ title, row, fields, close }: { title: string; row: Row; fields: Column[]; close: () => void }) {
  return <Card><CardContent>
    <div className="mb-4 flex items-center justify-between gap-3"><h2 className="text-lg font-semibold">{title}</h2>
      <button className={secondaryStyle} onClick={close}>Close details</button></div>
    <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">{fields.map((field) => <div key={field.key} className="min-w-0">
      <dt className="text-xs font-semibold text-[#4d655e]">{field.title}</dt>
      <dd className="wrap-break-word text-sm">{field.render ? field.render(row) : String(row[field.key] ?? "—")}</dd>
    </div>)}</dl>
  </CardContent></Card>
}

export function Medicines() {
  const canEdit = useSession().account.permissions.includes("catalog.write")
  const list = useListing()
  const [status, setStatus] = useState("all")
  const [category, setCategory] = useState("")
  const [editor, setEditor] = useState<Row | "new" | null>(null)
  const [selected, setSelected] = useState("")
  const [notice, setNotice] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const result = useResource<Page & { categories: string[] }>(list.url("/medicines", { status, category }), list.version)
  const detail = useResource<Row>(selected ? `/medicines/${selected}` : null, list.version)
  const cancel = () => setEditor(null)
  const categories: [string, string][] = [["", "All categories"]]
  for (const value of result?.data?.categories ?? (category ? [category] : [])) categories.push([value, value])

  async function deactivate() {
    setBusy(true)
    setError("")
    setNotice("")
    try {
      await save(`/medicines/${selected}/deactivate`)
      setNotice("Medicine deactivated.")
      list.refresh()
    } catch (error) {
      setError(error instanceof Error ? error.message : "Could not deactivate this medicine.")
    } finally {
      setBusy(false)
    }
  }

  return <>
    <Heading title="Medicines" description="Maintain the catalog, pricing, and stock reorder levels." />
    <div className="flex flex-wrap items-end gap-3">
      <Search value={list.q} onChange={list.search} />
      <Filter label="Category" value={category} onChange={(value) => { setCategory(value); list.setPage(1) }} options={categories} />
      <Filter label="Medicine status" value={status} onChange={(value) => { setStatus(value); list.setPage(1) }}
        options={[["all", "All statuses"], ["active", "Active"], ["inactive", "Inactive"]]} />
      {canEdit && <button className={buttonStyle} onClick={() => { setSelected(""); setEditor("new") }}>Add medicine</button>}
    </div>
    <Feedback message={notice} /><Feedback message={error} error />
    {canEdit && editor && <EditForm key={editor === "new" ? "new" : String(editor.sku)}
      title={editor === "new" ? "Add medicine" : "Edit medicine"} fields={editor === "new" ? [sku, ...medicineFields] : medicineFields}
      initial={editor === "new" ? {} : editor} onCancel={cancel} onSave={async (values) => {
        const record = editor === "new" ? await save<Row>("/medicines", values) : await save<Row>(`/medicines/${editor.sku}`, values, "PUT")
        setSelected(String(record.sku)); setNotice("Medicine saved."); cancel(); list.refresh()
      }} />}
    {selected && !detail && <p role="status">Loading medicine details…</p>}
    {detail?.error && <Feedback message={detail.error} error />}
    {detail?.data && <>
      <Details title={String(detail.data.name)} row={detail.data} close={() => { setSelected(""); cancel() }}
        fields={[...itemColumns, { key: "active", title: "Status", render: (row) => row.active ? "Active" : "Inactive" },
          ...medicineFields.filter((field) => field.key !== "name").map((field) =>
            field.key.endsWith("_price") ? moneyColumn(field.key, field.label) : { key: field.key, title: field.label })]} />
      {canEdit && <div className="flex gap-2">
        <button className={secondaryStyle} onClick={() => setEditor(detail.data ?? null)}>Edit medicine</button>
        {detail.data.active && <button className={secondaryStyle} disabled={busy} onClick={deactivate}>Deactivate medicine</button>}
      </div>}
    </>}
    <Listing result={result} label="Medicine catalog" identity="sku" page={list.page} onPage={list.setPage} retry={list.refresh}
      columns={[...itemColumns, { key: "category", title: "Category" }, moneyColumn("selling_price", "Selling price"),
        { key: "active", title: "Status", render: (row) => row.active ? "Active" : "Inactive" }]}
      actions={(row) => <button className={secondaryStyle} aria-label={`View ${row.sku}`}
        onClick={() => { setSelected(String(row.sku)); cancel() }}>View</button>} />
  </>
}

type InventorySummary = { valuation: string; on_hand: number; low: number; out: number }

export function Inventory() {
  const { account } = useSession()
  const actions = { receipt: "purchase.receive", sale: "sales.write", disposal: "inventory.write" } as const
  const allowedActions = (["receipt", "sale", "disposal"] as const).filter((type) => account.permissions.includes(actions[type]))
  const list = useListing()
  const history = useListing()
  const [status, setStatus] = useState("all")
  const [kind, setKind] = useState("all")
  const [operation, setOperation] = useState<"receipt" | "sale" | "disposal" | null>(null)
  const [notice, setNotice] = useState("")
  const stock = useResource<Page & { summary: InventorySummary }>(list.url("/inventory", { status }), list.version)
  const movements = useResource<Page>(history.url("/inventory/movements", { kind }), history.version)
  const summary = stock?.data?.summary
  const fields = operation === "receipt"
    ? [batchNumber, supplierCode, units, price, { key: "expected_on", label: "Expected delivery date", type: "date", optional: true }]
    : [sku, units, ...(operation === "disposal" ? [batchNumber] : [])]
  const labels = { receipt: "Receive stock", sale: "Record sale", disposal: "Dispose stock" }

  return <>
    <Heading title="Inventory" description="Monitor sellable stock and record receipts, sales, and disposals." />
    {summary && <Metrics values={[["Sellable stock value", money(summary.valuation)], ["Units on hand", summary.on_hand.toLocaleString()],
      ["Low-stock medicines", summary.low], ["Out of stock", summary.out]]} />}
    {allowedActions.length > 0 && <div className="flex flex-wrap gap-2">{allowedActions.map((type) =>
      <button key={type} className={type === "receipt" ? buttonStyle : secondaryStyle} onClick={() => { setOperation(type); setNotice("") }}>{labels[type]}</button>)}</div>}
    <Feedback message={notice} />
    {operation && allowedActions.includes(operation) && <EditForm key={operation} title={labels[operation]} fields={fields} onCancel={() => setOperation(null)}
      onSave={async (values) => {
        await save(operation === "receipt" ? "/inventory/receipts" : "/inventory/issues",
          operation === "receipt" ? values : { ...values, kind: operation })
        setOperation(null); setNotice("Stock movement recorded."); list.refresh(); history.refresh()
      }} />}
    <div className="flex flex-wrap items-end gap-3"><Search value={list.q} onChange={list.search} />
      <Filter label="Stock status" value={status} onChange={(value) => { setStatus(value); list.setPage(1) }}
        options={[["all", "All inventory"], ["low", "Low stock"], ["out", "Out of stock"], ["in_stock", "In stock"]]} /></div>
    <Listing result={stock} label="Stock balances" identity="sku" page={list.page} onPage={list.setPage} retry={list.refresh}
      columns={[...itemColumns, { key: "on_hand", title: "On hand" }, { key: "available", title: "Sellable" }, { key: "quarantined", title: "Quarantined" },
        { key: "expired", title: "Expired" }, { key: "reorder_level", title: "Reorder level" },
        moneyColumn("valuation", "Value"), { key: "status", title: "Status",
          render: (row) => !row.active ? "Inactive" : row.status === "out" ? "Out of stock" : row.status === "low" ? "Low stock" : "In stock" }]} />
    <h2 className="text-xl font-semibold">Transaction history</h2>
    <div className="flex flex-wrap items-end gap-3"><Search value={history.q} onChange={history.search} />
      <Filter label="Transaction type" value={kind} onChange={(value) => { setKind(value); history.setPage(1) }}
        options={[["all", "All transactions"], ["receipt", "Receipts"], ["sale", "Sales"], ["disposal", "Disposals"]]} /></div>
    <Listing result={movements} label="Transaction history" identity="id" page={history.page} onPage={history.setPage}
      retry={history.refresh} columns={movementColumns} />
  </>
}

export function Batches() {
  const canRegister = useSession().account.permissions.includes("batch.write")
  const list = useListing()
  const [editor, setEditor] = useState(false)
  const [notice, setNotice] = useState("")
  const result = useResource<Page>(list.url("/batches"), list.version)
  return <>
    <Heading title="Batches" description="Track lot quantities, manufacturing dates, and expiries." />
    <div className="flex flex-wrap items-end gap-3"><Search value={list.q} onChange={list.search} />
      {canRegister && <button className={buttonStyle} onClick={() => setEditor(true)}>Register batch</button>}</div>
    <Feedback message={notice} />
    {canRegister && editor && <EditForm title="Register batch" fields={[batchNumber, sku,
      { key: "manufactured_on", label: "Manufacture date", type: "date" }, { key: "expires_on", label: "Expiry date", type: "date" }]}
      onCancel={() => setEditor(false)} onSave={async (values) => {
        await save("/batches", values); setEditor(false); setNotice("Batch registered."); list.search(String(values.batch_number)); list.refresh()
      }} />}
    <Listing result={result} label="Batch register" identity="batch_number" page={list.page} onPage={list.setPage}
      retry={list.refresh} columns={batchColumns} />
  </>
}

export function Expiry() {
  const list = useListing()
  const [window, setWindow] = useState("30")
  const result = useResource<Page & { as_of: string; totals: { expired: number; days_30: number; days_60: number; days_90: number } }>(
    list.url("/expiry", { window }), list.version)
  const data = result?.data
  return <>
    <Heading title="Expiry alerts" description="Review stocked batches approaching expiry and expired batches awaiting disposal." />
    {data && <><p className="text-sm text-[#4d655e]">As of {data.as_of} UTC</p>
      <Metrics values={[["Expired", data.totals.expired], ["Within 30 days", data.totals.days_30],
        ["Within 60 days", data.totals.days_60], ["Within 90 days", data.totals.days_90]]} /></>}
    <div className="flex flex-wrap items-end gap-3"><Search value={list.q} onChange={list.search} />
      <Filter label="Expiry window" value={window} onChange={(value) => { setWindow(value); list.setPage(1) }}
        options={[["30", "Within 30 days"], ["60", "Within 60 days"], ["90", "Within 90 days"], ["expired", "Expired"]]} /></div>
    <Listing result={result} label="Expiry batches" identity="batch_number" page={list.page} onPage={list.setPage}
      retry={list.refresh} columns={batchColumns} />
  </>
}

type SupplierDetail = { code: string; name: string; contact_name: string; email: string; phone: string; address: string;
  products: Row[]; purchases: Page; metrics: { receipts: number; units: number; spend: string; scheduled: number; on_time: number } }

export function Suppliers() {
  const canEdit = useSession().account.permissions.includes("catalog.write")
  const list = useListing()
  const [selected, setSelected] = useState("")
  const [purchasePage, setPurchasePage] = useState(1)
  const [editor, setEditor] = useState<"new" | "edit" | "link" | null>(null)
  const [notice, setNotice] = useState("")
  const result = useResource<Page>(list.url("/suppliers"), list.version)
  const detail = useResource<SupplierDetail>(selected ? `/suppliers/${selected}?page=${purchasePage}` : null, list.version)
  const data = detail?.data
  const close = () => { setSelected(""); setEditor(null) }
  const profile: Row = data ? { code: data.code, name: data.name, email: data.email, contact_name: data.contact_name, phone: data.phone, address: data.address } : {}
  return <>
    <Heading title="Suppliers" description="Manage purchasing contacts, linked medicines, and delivery performance." />
    <div className="flex flex-wrap items-end gap-3"><Search value={list.q} onChange={list.search} />
      {canEdit && <button className={buttonStyle} onClick={() => { close(); setEditor("new") }}>Add supplier</button>}</div>
    <Feedback message={notice} />
    {canEdit && editor && <EditForm key={`${editor}:${selected}`} title={editor === "new" ? "Add supplier" : editor === "edit" ? "Edit supplier" : "Link medicine"}
      fields={editor === "new" ? [{ ...supplierCode, key: "code" }, ...supplierFields] : editor === "edit" ? supplierFields : [sku]}
      initial={editor === "edit" ? profile : {}} onCancel={() => setEditor(null)} onSave={async (values) => {
        const path = editor === "new" ? "/suppliers" : editor === "edit" ? `/suppliers/${selected}` : `/suppliers/${selected}/medicines`
        const record = await save<Row>(path, values, editor === "edit" ? "PUT" : "POST")
        if (editor === "new") { setSelected(String(record.code)); setPurchasePage(1) }
        setNotice(editor === "link" ? "Medicine linked." : "Supplier saved.")
        setEditor(null); list.refresh()
      }} />}
    {selected && !detail && <p role="status">Loading supplier profile…</p>}
    {detail?.error && <Feedback message={detail.error} error />}
    {data && <>
      <Details title={data.name} row={profile} close={close}
        fields={[{ key: "code", title: "Code" }, ...supplierFields.map((field) => ({ key: field.key, title: field.label }))]} />
      {canEdit && <div className="flex flex-wrap gap-2"><button className={secondaryStyle} onClick={() => setEditor("edit")}>Edit supplier</button>
        <button className={secondaryStyle} onClick={() => setEditor("link")}>Link medicine</button></div>}
      <Metrics values={[["Receipts", data.metrics.receipts], ["Units received", data.metrics.units],
        ["Purchase spend", money(data.metrics.spend)],
        ["On time (scheduled)", data.metrics.scheduled ? `${Math.round(100 * data.metrics.on_time / data.metrics.scheduled)}% (${data.metrics.on_time}/${data.metrics.scheduled})` : "No scheduled receipts"]]} />
      <Card><CardContent><h2 className="mb-3 text-lg font-semibold">Linked medicines</h2>
        <DataTable label="Linked medicines" columns={itemColumns} rows={data.products} identity="sku" /></CardContent></Card>
      <h2 className="text-lg font-semibold">Purchase history</h2>
      <Listing result={{ data: data.purchases }} label="Purchase history" columns={movementColumns} identity="id" page={purchasePage}
        onPage={setPurchasePage} retry={list.refresh} />
    </>}
    <Listing result={result} label="Supplier directory" identity="code" page={list.page} onPage={list.setPage} retry={list.refresh}
      columns={[{ key: "code", title: "Code" }, { key: "name", title: "Supplier" }, { key: "contact_name", title: "Contact" }, { key: "email", title: "Email" }]}
      actions={(row) => <button className={secondaryStyle} aria-label={`View ${row.code}`}
        onClick={() => { setSelected(String(row.code)); setPurchasePage(1); setEditor(null) }}>View</button>} />
  </>
}

export const businessPages: Partial<Record<string, () => JSX.Element>> = {
  "#medicines": Medicines, "#inventory": Inventory, "#batches": Batches, "#expiry": Expiry, "#suppliers": Suppliers,
}
