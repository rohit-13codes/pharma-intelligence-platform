import { useSession } from "@/AuthShell"
import { useState } from "react"
import { Card, CardContent } from "@/components/ui/card"
import { buttonStyle, DataTable, EditForm, Filter, inputStyle, Listing, Metrics, money, Search, secondaryStyle,
  request, useListing, useResource, type Page, type Row } from "@/business/ui"
import { ActionError, Dates, Field, labelColumns, LinesForm, panel, post, Section, SkuOptions, State,
  useAction, useDates, type LineInput } from "./CommerceUI"

const statuses = ["Draft", "Pending", "Approved", "Ordered", "Partially Received", "Received", "Cancelled", "Rejected"]
const transitions: Record<string, string[]> = {
  Draft: ["Pending", "Cancelled"], Pending: ["Approved", "Rejected", "Cancelled"],
  Approved: ["Ordered", "Cancelled"], Ordered: ["Cancelled"],
}
const conditions: [string, string][] = [["unknown", "Unknown"], ["sealed", "Sealed"], ["opened", "Opened"], ["damaged", "Damaged"]]
const amount = (value: unknown) => value === null || value === undefined ? "Unavailable" : money(value)
type Totals = { subtotal: string; discount: string; net: string; tax: string; total: string }
type Invoice = Totals & { number: string; cogs: string | null; items: Row[]; reversal: Row | null; returns: Row[] }
type Purchase = { decision?: { outcome: string; actor_id: string; decided_at: string; reason: string | null }; number: string; status: string; supplier_code: string; expected_on: string; total: string; items: Row[]; events: Row[]; receipts: Row[] }
type InvoiceInput = { items: { sku: string; quantity: string; unit_price: string }[]; discount_rate: string; tax_rate: string }

function InvoiceTotals({ data }: { data: Totals }) {
  return <Metrics values={[
    ["Subtotal", amount(data.subtotal)], ["Discount", amount(data.discount)],
    ["Net revenue", amount(data.net)], ["Tax", amount(data.tax)], ["Invoice total", amount(data.total)],
  ]} />
}

export function Sales() {
  const { account } = useSession()
  const canReturn = account.permissions.includes("sales.return")
  const listing = useListing()
  const dates = useDates()
  const [selected, setSelected] = useState("")
  const [quote, setQuote] = useState<{ body: InvoiceInput; totals: Totals }>()
  const [reverse, setReverse] = useState(false)
  const [history, setHistory] = useState("invoices")
  const action = useAction()
  const list = useResource<Page>(listing.url(history === "invoices" ? "/commerce/invoices" : "/commerce/sales-history", dates.params), listing.version)
  const detail = useResource<Invoice>(selected ? "/commerce/invoices/" + selected : null, listing.version)
  const catalog = useResource<Page>("/medicines?status=active&size=100")
  const range = {
    ...dates,
    setStart: (value: string) => { dates.setStart(value); listing.setPage(1) },
    setEnd: (value: string) => { dates.setEnd(value); listing.setPage(1) },
  }
  async function preview(lines: LineInput[], data: FormData) {
    setQuote(undefined)
    const body = {
      items: lines.map((line) => ({ sku: line.item, quantity: line.quantity, unit_price: line.price })),
      discount_rate: String(data.get("discount_rate")), tax_rate: String(data.get("tax_rate")),
    }
    setQuote({ body, totals: await post<Totals>("/commerce/invoices/preview", body) })
  }
  return <Section title="Sales Management" description="Create USD invoices, inspect batch allocations, and reverse a posted invoice.">
    <SkuOptions data={catalog?.data} />
    {account.permissions.includes("sales.write") && <LinesForm title="New invoice" itemLabel="Medicine SKU" priceLabel="Unit price (USD)" actionLabel="Preview invoice" onSubmit={preview}>
      <div className="grid gap-2 sm:grid-cols-2">
        <Field label="Discount (%)"><input className={inputStyle} name="discount_rate" type="number" min="0" max="100" step="0.01" defaultValue="0" required /></Field>
        <Field label="Tax (%)"><input className={inputStyle} name="tax_rate" type="number" min="0" max="100" step="0.01" defaultValue="0" required /></Field>
      </div>
    </LinesForm>}
    {quote && <Card><CardContent className={panel}>
      <h2 className="font-semibold">Invoice preview</h2>
      <ul className="space-y-1 text-sm">{quote.body.items.map((line, index) =>
        <li key={index}>{line.sku} · {line.quantity} units at {amount(line.unit_price)}</li>)}</ul>
      <InvoiceTotals data={quote.totals} />
      <ActionError error={action.error} />
      <div className="flex flex-wrap gap-2">
        <button className={buttonStyle} disabled={action.busy} onClick={() => void action.run(async () => {
          const invoice = await post<Invoice>("/commerce/invoices", quote.body)
          setSelected(invoice.number); setReverse(false); setQuote(undefined); listing.refresh()
        })}>{action.busy ? "Posting…" : "Confirm and post invoice"}</button>
        <button className={secondaryStyle} disabled={action.busy} onClick={() => setQuote(undefined)}>Close preview</button>
      </div>
    </CardContent></Card>}
    {selected && <Card><CardContent className={panel}>
      <State result={detail}>{(invoice) => <>
        <h2 className="break-all font-semibold">{invoice.number}</h2>
        <p role="status">{invoice.reversal ? "Reversed" : "Posted"} · Cost of goods sold {amount(invoice.cogs)}</p>
        <InvoiceTotals data={invoice} />
        <DataTable label="Invoice allocations" rows={invoice.items} identity="reference" columns={labelColumns(
          ["sku", "SKU"], ["batch_number", "Batch"], ["quantity", "Units"], ["returned", "Returned"], ["net", "Net USD"], ["unit_cost", "Unit cost USD"])} />
        {invoice.reversal && <p className="text-sm break-words">{invoice.reversal.returned_on} · {invoice.reversal.reason}</p>}
        {canReturn && !invoice.reversal && !invoice.returns.length && !reverse && <button className={secondaryStyle} onClick={() => setReverse(true)}>Reverse invoice</button>}
        {canReturn && !invoice.reversal && !invoice.returns.length && reverse && <EditForm title="Confirm full reversal" initial={{ condition: "unknown" }} fields={[{ key: "reason", label: "Reason", maxLength: 250 }, { key: "condition", label: "Condition", options: conditions }]}
          button="Return all invoice items" onCancel={() => setReverse(false)} onSave={async (values) => {
            await post("/commerce/invoices/" + selected + "/reverse", values)
            setReverse(false); listing.refresh()
          }} />}
        {invoice.returns.length > 0 && <DataTable label="Return history" rows={invoice.returns} identity="return_key"
          columns={labelColumns(["return_key", "Return"], ["returned_on", "Date"], ["reason", "Reason"])} />}
        {canReturn && !invoice.reversal && invoice.items.some((row) => Number(row.returned) < Number(row.quantity)) &&
          <details key={invoice.number + "/" + invoice.returns.length}>
            <summary className="cursor-pointer font-medium">Return selected units</summary>
            <EditForm title="Record item return" button="Quarantine returned units" initial={{ condition: "unknown" }}
              fields={[
                { key: "return_key", label: "Return reference", maxLength: 32 },
                { key: "reason", label: "Reason", maxLength: 250 },
                { key: "condition", label: "Condition", options: conditions },
                ...invoice.items.filter((row) => Number(row.returned) < Number(row.quantity)).map((row) => ({
                  key: String(row.reference), label: `${row.sku} · ${row.batch_number} (up to ${Number(row.quantity) - Number(row.returned)})`,
                  type: "number", min: "1", step: "1", optional: true,
                })),
              ]}
              onSave={async (values) => {
                const items = invoice.items.filter((row) => values[String(row.reference)])
                  .map((row) => ({ reference: row.reference, quantity: values[String(row.reference)] }))
                if (!items.length) throw new Error("Enter at least one return quantity.")
                await post("/commerce/invoices/" + selected + "/returns", {
                  items, return_key: String(values.return_key).toUpperCase(), reason: values.reason, condition: values.condition,
                })
                listing.refresh()
              }} />
          </details>}
      </>}</State>
    </CardContent></Card>}
    <div className="flex flex-wrap items-end gap-3">
      <Filter label="Sales view" value={history} onChange={(value) => { setHistory(value); listing.search("") }}
        options={[["invoices", "Invoices"], ["lines", "All retail sale lines"]]} />
      <Search value={listing.q} onChange={listing.search} /><Dates dates={range} />
    </div>
    <Listing result={list} label={history === "invoices" ? "Sales invoices" : "Retail sale history"}
      identity={history === "invoices" ? "number" : "reference"}
      columns={history === "invoices" ? labelColumns(["number", "Invoice"], ["sold_on", "Date"], ["status", "Status"], ["total", "Total USD"])
        : labelColumns(["reference", "Reference"], ["sku", "SKU"], ["sold_on", "Date"], ["quantity", "Units"], ["unit_price", "Unit price USD"], ["invoice_number", "Invoice"])}
      page={listing.page} onPage={listing.setPage} retry={listing.refresh}
      actions={(row) => {
        const number = row.number ?? row.invoice_number
        return number ? <button className={secondaryStyle} onClick={() => { setSelected(String(number)); setReverse(false) }}>View</button> : null
      }} />
  </Section>
}

export function Purchases() {
  const { account } = useSession()
  const canPurchase = account.permissions.includes("purchase.create")
  const canReview = account.permissions.includes("purchase.approve")
  const [rejection, setRejection] = useState("")
  const listing = useListing()
  const dates = useDates()
  const [status, setStatus] = useState("")
  const [selected, setSelected] = useState("")
  const [pending, setPending] = useState("")
  const action = useAction()
  const orderUrl = "/commerce/purchase-orders"
  const detail = useResource<Purchase>(selected ? orderUrl + "/" + selected : null, listing.version)
  const orders = useResource<Page>(listing.url(orderUrl, { status, ...dates.params }), listing.version)
  const suppliers = useResource<Page>("/suppliers?size=100")
  const catalog = useResource<Page>("/medicines?status=active&size=100")
  const range = {
    ...dates,
    setStart: (value: string) => { dates.setStart(value); listing.setPage(1) },
    setEnd: (value: string) => { dates.setEnd(value); listing.setPage(1) },
  }
  const performance = useResource<Row[]>(account.permissions.includes("finance.read") ? "/commerce/supplier-performance?" + new URLSearchParams(dates.params) : null, listing.version)
  return <Section title="Purchase Orders" description="An independent authorized reviewer decides submitted orders. Register delivery batches before receiving them.">
    <SkuOptions data={catalog?.data} />
    {canPurchase && <LinesForm title="New purchase order" itemLabel="Medicine SKU" priceLabel="Unit cost (USD)" actionLabel="Create draft"
      onSubmit={async (lines, data) => {
        const purchase = await post<Purchase>(orderUrl, {
          supplier_code: String(data.get("supplier_code")).toUpperCase(), expected_on: data.get("expected_on"),
          items: lines.map((line) => ({ sku: line.item, quantity: line.quantity, unit_cost: line.price })),
        })
        setSelected(purchase.number); setPending(""); listing.refresh()
      }}>
      <div className="grid gap-2 sm:grid-cols-2">
        <Field label="Supplier code"><input className={inputStyle} name="supplier_code" list="purchase-suppliers" required maxLength={32} />
          <datalist id="purchase-suppliers">{suppliers?.data?.items.map((row) =>
            <option key={String(row.code)} value={String(row.code)}>{String(row.name)}</option>)}</datalist>
        </Field>
        <Field label="Expected delivery"><input className={inputStyle} name="expected_on" type="date" required /></Field>
      </div>
    </LinesForm>}
    {selected && <Card><CardContent className={panel}>
      <State result={detail}>{(order) => <>
        <h2 className="break-all font-semibold">{order.number}</h2>
        <p role="status">{order.status} · Delivery expected {order.expected_on} · {amount(order.total)}</p>
        <DataTable label="Purchase order lines" rows={order.items} identity="sku" columns={labelColumns(
          ["sku", "SKU"], ["quantity", "Ordered"], ["received", "Received"], ["unit_cost", "Unit cost USD"])} />
        <div className="flex flex-wrap gap-2">{transitions[order.status]?.filter((next) => ["Approved", "Rejected"].includes(next) ? canReview : canPurchase).map((next) =>
          <button key={next} className={secondaryStyle} onClick={() => setPending(next)}>{next === "Pending" ? "Submit for approval" : next === "Approved" ? "Approve" : next === "Rejected" ? "Reject" : next === "Ordered" ? "Mark ordered" : "Cancel order"}</button>)}</div>
        {pending && <div className="space-y-2 rounded-lg border p-3" role="group" aria-label="Confirm status change">
          <p>Change order status to {pending}?</p>
          {pending === "Rejected" && <Field label="Rejection reason"><input className={inputStyle}
            value={rejection} maxLength={250} onChange={(event) => setRejection(event.target.value)} /></Field>}
          <ActionError error={action.error} />
          <button className={buttonStyle} disabled={action.busy || (pending === "Rejected" && !rejection.trim())} onClick={() => void action.run(async () => {
            await post(orderUrl + "/" + selected + "/status", { status: pending, reason: pending === "Rejected" ? rejection : null })
            setPending(""); listing.refresh()
          })}>Confirm status change</button>{" "}
          <button className={secondaryStyle} disabled={action.busy} onClick={() => setPending("")}>Go back</button>
        </div>}
        {account.permissions.includes("purchase.receive") && ["Ordered", "Partially Received"].includes(order.status) &&
          <LinesForm key={selected + "/" + order.receipts.length} title="Receive goods" itemLabel="Batch number" actionLabel="Post receipt"
            onSubmit={async (lines, data) => {
              await post(orderUrl + "/" + selected + "/receipts", {
                receipt_key: String(data.get("receipt_key")).toUpperCase(),
                items: lines.map((line) => ({ batch_number: line.item, quantity: line.quantity })),
              })
              listing.refresh()
            }}>
            <Field label="Delivery receipt reference"><input className={inputStyle} name="receipt_key" required maxLength={32} /></Field>
          </LinesForm>}
        <DataTable label="Status history" rows={order.events} identity="id" columns={labelColumns(["status", "Status"], ["occurred_at", "UTC timestamp"])} />
        <DataTable label="Goods receipt history" rows={order.receipts} identity="receipt_key" columns={labelColumns(["receipt_key", "Reference"], ["received_on", "Date"])} />
      </>}</State>
    </CardContent></Card>}
    <div className="flex flex-wrap items-end gap-3">
      <Search value={listing.q} onChange={listing.search} />
      <Filter label="Order status" value={status} onChange={(value) => { setStatus(value); listing.setPage(1) }} options={[
        ["", "All statuses"], ...statuses.map((value): [string, string] => [value, value]),
      ]} />
      <Dates dates={range} />
    </div>
    <Listing result={orders} label="Purchase orders" identity="number" page={listing.page} onPage={listing.setPage} retry={listing.refresh}
      columns={labelColumns(["number", "Order"], ["supplier_code", "Supplier"], ["status", "Status"], ["expected_on", "Expected"])}
      actions={(row) => <button className={secondaryStyle} onClick={() => { setSelected(String(row.number)); setPending("") }}>View</button>} />
    {(account.permissions.includes("finance.read") || account.permissions.includes("catalog.write")) && <Card><CardContent className={panel}>
      <h2 className="font-semibold">Supplier performance</h2>
      {account.permissions.includes("catalog.write") && <EditForm title="Configure supplier lead time" fields={[
        { key: "code", label: "Supplier code", maxLength: 32 },
        { key: "days", label: "Lead time (days)", type: "number", min: "1", step: "1" },
      ]} button="Save lead time" onSave={async (values) => {
        await request("/commerce/suppliers/" + encodeURIComponent(String(values.code).toUpperCase()) + "/lead-time", {
          method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ days: values.days }),
        })
        listing.refresh()
      }} />}
      {account.permissions.includes("finance.read") && <State result={performance}>{(rows) => <DataTable label="Supplier performance" rows={rows} identity="code" columns={labelColumns(
        ["name", "Supplier"], ["receipt_lines", "Receipt lines"], ["spend", "Spend USD"], ["mean_lead_days", "Mean lead days"],
        ["lead_time_lines", "Lines with lead time"], ["configured_lead_days", "Configured lead days"], ["on_time_rate", "On-time %"])} />}</State>}
    </CardContent></Card>}
  </Section>
}
