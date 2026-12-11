import { useState, type FormEvent, type ReactNode } from "react"
import { Card, CardContent } from "@/components/ui/card"
import { buttonStyle, inputStyle, secondaryStyle, request, type Page, type Row } from "@/business/ui"

export const panel = "space-y-4 pt-5"
export const fieldStyle = "flex min-w-0 flex-col gap-1 text-sm font-medium"
export const labelColumns = (...entries: [string, string][]) => entries.map(([key, title]) => ({ key, title }))

export function post<T>(path: string, data: object) {
  return request<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) })
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className={fieldStyle}>{label}{children}</label>
}

export function Section({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return <section className="min-w-0 space-y-4">
    <header><h1 className="text-2xl font-semibold">{title}</h1>{description && <p className="text-sm text-[#4d655e]">{description}</p>}</header>
    {children}
  </section>
}

export function useDates() {
  const [start, setStart] = useState("")
  const [end, setEnd] = useState("")
  const params: Record<string, string> = {}
  if (start) params.start = start
  if (end) params.end = end
  return { start, end, setStart, setEnd, params }
}

export function Dates({ dates }: { dates: { start: string; end: string; setStart: (value: string) => void; setEnd: (value: string) => void } }) {
  return <>
    <Field label="From date"><input className={inputStyle} type="date" value={dates.start} max={dates.end || undefined} onChange={(e) => dates.setStart(e.target.value)} /></Field>
    <Field label="Through date"><input className={inputStyle} type="date" value={dates.end} min={dates.start || undefined} onChange={(e) => dates.setEnd(e.target.value)} /></Field>
  </>
}

export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  async function run(action: () => Promise<void>) {
    if (busy) return
    setBusy(true)
    setError("")
    try { await action() } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not complete the request.")
    } finally { setBusy(false) }
  }
  return { busy, error, run }
}

export function ActionError({ error }: { error: string }) {
  return error ? <p role="alert" className="break-words text-sm text-red-700">{error}</p> : null
}

export function State<T>({ result, children }: { result?: { data?: T; error?: string }; children: (data: T) => ReactNode }) {
  if (!result) return <p role="status">Loading…</p>
  if (result.error) return <ActionError error={result.error} />
  return result.data === undefined ? null : children(result.data)
}

export type LineInput = { item: string; quantity: string; price: string }
const blankLine = { item: "", quantity: "", price: "" }

export function LinesForm({ title, itemLabel, priceLabel, children, actionLabel, onSubmit }: {
  title: string; itemLabel: string; priceLabel?: string; children?: ReactNode; actionLabel: string
  onSubmit: (lines: LineInput[], data: FormData) => Promise<void>
}) {
  const [lines, setLines] = useState([{ ...blankLine, id: 0 }])
  const [nextId, setNextId] = useState(1)
  const action = useAction()
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    void action.run(() => onSubmit(lines, data))
  }
  function update(id: number, change: Partial<LineInput>) {
    setLines((previous) => previous.map((line) => line.id === id ? { ...line, ...change } : line))
  }
  return <Card><CardContent className={panel}>
    <h2 className="font-semibold">{title}</h2>
    <form aria-label={title} className="space-y-3" onSubmit={submit}>
      <fieldset className="space-y-3" disabled={action.busy}>
        {children}
        {lines.map((line, index) => <div key={line.id} className="grid items-end gap-2 rounded-lg border border-[#e7eeea] p-3 sm:grid-cols-4">
          <Field label={itemLabel + " " + (index + 1)}><input className={inputStyle} required maxLength={40} value={line.item}
            list={itemLabel === "Medicine SKU" ? "commerce-skus" : undefined}
            onChange={(e) => update(line.id, { item: e.target.value.toUpperCase() })} /></Field>
          <Field label={"Quantity " + (index + 1)}><input className={inputStyle} required type="number" min="1" max="100000000" value={line.quantity}
            onChange={(e) => update(line.id, { quantity: e.target.value })} /></Field>
          {priceLabel && <Field label={priceLabel + " " + (index + 1)}><input className={inputStyle} required type="number" min="0" step="0.01" value={line.price}
            onChange={(e) => update(line.id, { price: e.target.value })} /></Field>}
          {lines.length > 1 && <button className={secondaryStyle} type="button" aria-label={"Remove item " + (index + 1)}
            onClick={() => setLines(lines.filter((entry) => entry.id !== line.id))}>Remove</button>}
        </div>)}
        <div className="flex flex-wrap gap-2">
          <button className={secondaryStyle} type="button" disabled={lines.length >= 100}
            onClick={() => { setLines([...lines, { ...blankLine, id: nextId }]); setNextId(nextId + 1) }}>Add item</button>
          <button className={buttonStyle}>{action.busy ? "Working…" : actionLabel}</button>
        </div>
      </fieldset>
      <ActionError error={action.error} />
    </form>
  </CardContent></Card>
}

export function SkuOptions({ data }: { data?: Page<Row> }) {
  return <datalist id="commerce-skus">{data?.items.map((row) =>
    <option key={String(row.sku)} value={String(row.sku)}>{String(row.name)}</option>)}</datalist>
}
