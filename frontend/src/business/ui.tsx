import { apiFetch } from "@/lib/session"
import { useEffect, useState, type FormEvent, type ReactNode } from "react"
import { Card, CardContent } from "@/components/ui/card"

export type Row = Record<string, string | number | boolean | null>
export type Page<T extends Row = Row> = { items: T[]; total: number; page: number; size: number }
export type Field = { key: string; label: string; type?: string; min?: string; step?: string; maxLength?: number; pattern?: string; optional?: boolean; options?: readonly (readonly [string, string])[] }
export type Column = { key: string; title: string; render?: (row: Row) => ReactNode }

export const inputStyle = "rounded-lg border border-[#d2e0d8] bg-white px-3 py-2 text-sm text-[#172d28]"
export const buttonStyle = "rounded-lg bg-[#226451] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
export const secondaryStyle = "rounded-lg border border-[#d2e0d8] bg-white px-3 py-2 text-sm font-semibold text-[#225444] disabled:opacity-50"
const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" })

export function money(value: unknown) {
  return usd.format(Number(value))
}

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await apiFetch(`/api${path}`, options)
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = data?.detail
    if (typeof detail === "string") throw new Error(detail)
    if (Array.isArray(detail)) {
      throw new Error(detail.map((error) => error.message ? `Row ${error.row}: ${error.message}` : `${error.loc?.at(-1) ?? "Input"}: ${error.msg}`).join(". "))
    }
    throw new Error("The service could not complete the request.")
  }
  return data
}

export function save<T>(path: string, values?: Row, method = "POST") {
  const options: RequestInit = { method }
  if (values) {
    options.headers = { "Content-Type": "application/json" }
    options.body = JSON.stringify(values)
  }
  return request<T>(path, options)
}

export function useResource<T>(path: string | null, version = 0) {
  const key = `${path}|${version}`
  const [result, setResult] = useState<{ key: string; data?: T; error?: string }>()
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    request<T>(path, { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setResult({ key, data }) })
      .catch((error: Error) => { if (!controller.signal.aborted) setResult({ key, error: error.message }) })
    return () => controller.abort()
  }, [key, path])
  return result?.key === key ? result : undefined
}

export function useListing() {
  const [q, setQuery] = useState("")
  const [page, setPage] = useState(1)
  const [version, setVersion] = useState(0)
  return {
    q, page, setPage, version,
    search: (value: string) => { setQuery(value); setPage(1) },
    refresh: () => setVersion((previous) => previous + 1),
    url: (path: string, filters: Record<string, string> = {}) =>
      `${path}?${new URLSearchParams({ q, page: String(page), ...filters })}`,
  }
}

export function Filter({ label, value, onChange, options }: {
  label: string; value: string; onChange: (value: string) => void; options: readonly (readonly [string, string])[]
}) {
  return <label className="flex flex-col gap-1 text-xs font-semibold text-[#4d655e]">{label}
    <select aria-label={label} className={inputStyle} value={value} onChange={(event) => onChange(event.target.value)}>
      {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
    </select>
  </label>
}

export function Search({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs font-semibold text-[#4d655e]">Search
    <input className={inputStyle} type="search" value={value} maxLength={100} onChange={(event) => onChange(event.target.value)} />
  </label>
}

export function DataTable<T extends Row>({ label, columns, rows, identity, actions }: {
  label: string; columns: Column[]; rows: T[]; identity: string; actions?: (row: T) => ReactNode
}) {
  if (!rows.length) return <p role="status" className="py-3 text-sm text-[#4d655e]">No records match this view.</p>
  return <div className="relative overflow-x-auto rounded-lg" tabIndex={0} role="region" aria-label={label}>
    <table className="w-full text-left text-sm" aria-label={label}>
      <thead className="bg-[#f1f6f3] text-xs text-[#4d655e]">
        <tr>{columns.map((column) => <th key={column.key} scope="col" className="px-3 py-2.5">{column.title}</th>)}
          {actions && <th scope="col" className="p-2">Actions</th>}</tr>
      </thead>
      <tbody>{rows.map((row) => <tr key={String(row[identity])} className="border-b border-[#e7eeea] last:border-0">
        {columns.map((column) => <td key={column.key} className="px-3 py-2.5">{column.render ? column.render(row) : String(row[column.key] ?? "—")}</td>)}
        {actions && <td className="p-2">{actions(row)}</td>}
      </tr>)}</tbody>
    </table>
  </div>
}

export function Listing<T extends Row>({ result, label, columns, identity, page, onPage, retry, actions }: {
  result?: { data?: Page<T>; error?: string }; label: string; columns: Column[]; identity: string;
  page: number; onPage: (page: number) => void; retry: () => void; actions?: (row: T) => ReactNode
}) {
  return <Card><CardContent>
    {!result && <p role="status">Loading {label.toLowerCase()}…</p>}
    {result?.error && <div role="alert" className="flex flex-wrap items-center gap-3"><p>{result.error}</p>
      <button className={secondaryStyle} onClick={retry}>Retry</button></div>}
    {result?.data && <>
      <DataTable label={label} columns={columns} rows={result.data.items} identity={identity} actions={actions} />
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-sm text-[#4d655e]">
        <span>{result.data.total.toLocaleString()} records · Page {page} of {Math.max(1, Math.ceil(result.data.total / result.data.size))}</span>
        <div className="flex gap-2">
          <button className={secondaryStyle} disabled={page === 1} onClick={() => onPage(page - 1)}>Previous</button>
          <button className={secondaryStyle} disabled={page * result.data.size >= result.data.total} onClick={() => onPage(page + 1)}>Next</button>
        </div>
      </div>
    </>}
  </CardContent></Card>
}

export function EditForm({ title, fields, initial = {}, onSave, onCancel, button = "Save" }: {
  title: string; fields: Field[]; initial?: Row; onSave: (values: Row) => Promise<void>;
  onCancel?: () => void; button?: string
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = event.currentTarget
    const data = new FormData(form)
    const values: Row = {}
    for (const field of fields) {
      const raw = String(data.get(field.key) ?? "")
      const value = field.type === "password" ? raw : raw.trim()
      values[field.key] = value || null
    }
    setError("")
    setBusy(true)
    try {
      await onSave(values)
      for (const field of fields.filter((item) => item.type === "password")) {
        const input = form.elements.namedItem(field.key)
        if (input instanceof HTMLInputElement) input.value = ""
      }
    } catch (error) {
      setError(error instanceof Error ? error.message : "Could not save this record.")
    } finally {
      setBusy(false)
    }
  }
  return <Card><CardContent>
    <h2 className="mb-4 text-lg font-semibold">{title}</h2>
    <form aria-label={title} onSubmit={submit} className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {fields.map((field) => <label key={field.key} className="flex flex-col gap-1 text-xs font-semibold text-[#4d655e]">{field.label}
          {field.options ? <select name={field.key} className={inputStyle} defaultValue={String(initial[field.key] ?? "")} required={!field.optional}>
            {field.options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select> : <input className={inputStyle} name={field.key} type={field.type ?? "text"} required={!field.optional}
            min={field.min} step={field.step} pattern={field.pattern} maxLength={field.type === "password" ? undefined : field.maxLength} defaultValue={String(initial[field.key] ?? "")} />}
        </label>)}
      </div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      <div className="flex gap-2">
        <button className={buttonStyle} disabled={busy}>{busy ? "Saving…" : button}</button>
        {onCancel && <button type="button" className={secondaryStyle} disabled={busy} onClick={onCancel}>Cancel</button>}
      </div>
    </form>
  </CardContent></Card>
}

export function Metrics({ values }: { values: [string, ReactNode][] }) {
  return <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">{values.map(([label, value]) => <Card key={label}>
    <CardContent><p className="text-xs font-semibold text-[#4d655e]">{label}</p><p className="mt-2 text-xl font-semibold">{value}</p></CardContent>
  </Card>)}</div>
}
