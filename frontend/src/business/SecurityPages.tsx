import { useState } from "react"
import { useSession } from "@/AuthShell"
import { authRequest } from "@/lib/session"
import { Card, CardContent } from "@/components/ui/card"
import { EditForm, Filter, inputStyle, Listing, Search, secondaryStyle,
  useListing, useResource, type Page, type Row } from "@/business/ui"
import { Dates, labelColumns, panel, post, Section, State, useDates } from "./CommerceUI"

const roles = ["administrator", "manager", "pharmacist", "inventory_manager", "data_analyst", "viewer"]
const choices = roles.map((role): [string, string] => [role, role.replaceAll("_", " ")])

export function Profile() {
  const { account, end } = useSession()
  return <Section title="User profile">
    <Card><CardContent className={panel}>
      <p className="font-semibold">{account.username}</p>
      <p>{account.roles.map((role) => role.replaceAll("_", " ")).join(", ")}</p>
      <details><summary className="cursor-pointer">Effective permissions</summary>
        <ul className="grid gap-1 text-sm sm:grid-cols-2">{account.permissions.map((key) => <li key={key}>{key}</li>)}</ul>
      </details>
    </CardContent></Card>
    <EditForm title="Change password" button="Update password" fields={[
      { key: "current_password", label: "Current password", type: "password" },
      { key: "new_password", label: "New password (12–128 characters)", type: "password" },
    ]} onSave={async (values) => { await authRequest("password", "POST", values); end() }} />
  </Section>
}

export function Users() {
  const { account } = useSession()
  const listing = useListing()
  const [selected, setSelected] = useState<Row>()
  const [notice, setNotice] = useState("")
  const list = useResource<Page>(listing.url("/auth/users"), listing.version)
  return <Section title="User management">
    <EditForm title="Create account" button="Create account" fields={[
      { key: "username", label: "Username", maxLength: 64 },
      { key: "password", label: "Initial password (12–128 characters)", type: "password" },
      { key: "role", label: "Role", options: choices },
    ]} initial={{ role: "viewer" }} onSave={async (values) => {
      await authRequest("users", "POST", { username: values.username, password: values.password, roles: [values.role] })
      setNotice("Account created."); listing.refresh()
    }} />
    {notice && <p role="status">{notice}</p>}
    {selected && <EditForm key={String(selected.id)} title={"Edit " + selected.username} button="Save account"
      initial={{ access: selected.active ? "active" : "disabled", role: selected.role }}
      fields={[{ key: "role", label: "Role", options: choices },
        { key: "access", label: "Account access", options: [["active", "Active"], ["disabled", "Disabled"]] }]}
      onCancel={() => setSelected(undefined)}
      onSave={async (values) => {
        await authRequest("users/" + selected.id, "PUT", { active: values.access === "active", roles: [values.role] })
        setSelected(undefined); setNotice("Account updated."); listing.refresh()
      }} />}
    <Search value={listing.q} onChange={listing.search} />
    <Listing result={list} label="User accounts" identity="id" page={listing.page} onPage={listing.setPage} retry={listing.refresh}
      columns={[...labelColumns(["username", "Username"]),
        { key: "roles", title: "Roles", render: (row) => String(row.roles).replaceAll("_", " ") },
        { key: "active", title: "Status", render: (row) => row.active ? "Active" : row.registration_status === "approved"
          ? "Disabled" : registrationLabels[String(row.registration_status)] ?? "Disabled" }]}
      actions={(row) => row.id === account.id || (row.registration_status && row.registration_status !== "approved") ? null : <button className={secondaryStyle} onClick={() =>
        setSelected({ ...row, role: String(row.roles).split(",")[0] })}>Edit</button>} />
  </Section>
}

type RoleGrants = { role: string; permissions: string[] }

export function Roles() {
  const [version, setVersion] = useState(0)
  const [selected, setSelected] = useState("viewer")
  const [grants, setGrants] = useState<string[] | null>(null)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)
  const result = useResource<RoleGrants[]>("/auth/roles", version)
  return <Section title="Roles and permissions">
    <State result={result}>{(data) => {
      const selection = data.find((role) => role.role === selected)
      const all = data.find((role) => role.role === "administrator")?.permissions ?? []
      const effective = grants ?? selection?.permissions ?? []
      return <Card><CardContent className={panel}>
        <Filter label="Role" value={selected} options={choices} onChange={(name) => {
          setSelected(name); setGrants(null); setError(""); setSaved(false)
        }} />
        <form className="space-y-3" onSubmit={(event) => {
          event.preventDefault(); setBusy(true); setError(""); setSaved(false)
          void authRequest("roles/" + selected, "PUT", { permissions: effective })
            .then(() => { setSaved(true); setVersion(version + 1) })
            .catch((failure: Error) => setError(failure.message)).finally(() => setBusy(false))
        }}>
          <fieldset className="grid gap-2 sm:grid-cols-2" disabled={busy || selected === "administrator"}>
            <legend className="font-semibold">Granted permissions</legend>
            {all.filter((key) => selected === "administrator" || !["users.manage", "roles.manage", "audit.read"].includes(key))
              .map((key) => <label key={key} className="flex items-center gap-2">
                <input type="checkbox" checked={effective.includes(key)} onChange={(event) => {
                  setSaved(false)
                  setGrants(event.target.checked ? [...effective, key] : effective.filter((value) => value !== key))
                }} />{key}
              </label>)}
          </fieldset>
          {selected !== "administrator" && <button className={secondaryStyle} disabled={busy}>Save permissions</button>}
          {error && <p role="alert">{error}</p>}{saved && <p role="status">Permissions saved.</p>}
        </form>
      </CardContent></Card>
    }}</State>
  </Section>
}

export function Audit() {
  const listing = useListing()
  const dates = useDates()
  const [action, setAction] = useState("")
  const list = useResource<Page>(listing.url("/auth/audit", { action, ...dates.params }), listing.version)
  return <Section title="Audit logs">
    <div className="flex flex-wrap gap-3"><label className="grid gap-1">Action
      <input className={inputStyle} value={action} onChange={(event) => { setAction(event.target.value); listing.setPage(1) }} />
    </label><Dates dates={dates} /></div>
    <Listing result={list} label="Audit events" identity="id" page={listing.page} onPage={listing.setPage} retry={listing.refresh}
      columns={[...labelColumns(["occurred_at", "Timestamp"], ["actor_id", "Actor"], ["action", "Action"],
        ["resource_id", "Resource"], ["outcome", "Outcome"]),
        { key: "details", title: "Details", render: (row) => <details><summary>View</summary>
          <pre className="max-w-80 whitespace-pre-wrap break-words text-xs">{JSON.stringify({
            correlation: row.correlation_id, before: row.before, after: row.after,
          }, null, 2)}</pre></details> }]} />
  </Section>
}

export function Quarantine() {
  const { account } = useSession()
  const listing = useListing()
  const [status, setStatus] = useState("Pending")
  const [selected, setSelected] = useState<Row>()
  const list = useResource<Page>(listing.url("/quarantine", status ? { status } : {}), listing.version)
  return <Section title="Return quarantine" description="Returned units stay unavailable for sale while awaiting an inspection decision.">
    {selected && <EditForm key={String(selected.movement_id)} title={"Inspect return " + selected.movement_id}
      button="Confirm disposition" initial={{ disposition: selected.condition === "sealed" ? "release" : "dispose" }}
      fields={[
        { key: "disposition", label: "Disposition", options: selected.condition === "sealed" ?
          [["release", "Release to inventory"], ["dispose", "Dispose"]] : [["dispose", "Dispose"]] },
        { key: "note", label: "Inspection note", maxLength: 250 },
      ]} onCancel={() => setSelected(undefined)} onSave={async (values) => {
        await post("/quarantine/" + selected.movement_id + "/inspection", values)
        setSelected(undefined); listing.refresh()
      }} />}
    <div className="flex flex-wrap gap-3"><Search value={listing.q} onChange={listing.search} />
      <Filter label="Inspection status" value={status} onChange={(value) => { setStatus(value); listing.setPage(1) }}
        options={[["", "All dispositions"], ["Pending", "Pending"], ["Released", "Released"], ["Disposed", "Disposed"]]} />
    </div>
    <Listing result={list} label="Quarantined returns" identity="movement_id" page={listing.page} onPage={listing.setPage} retry={listing.refresh}
      columns={labelColumns(["invoice_number", "Invoice"], ["batch_number", "Batch"], ["quantity", "Units"],
        ["condition", "Condition"], ["reason", "Return reason"], ["status", "Inspection status"])}
      actions={(row) => row.status === "Pending" && account.permissions.includes("quarantine.manage") ?
        <button className={secondaryStyle} onClick={() => setSelected(row)}>Inspect</button> : null} />
  </Section>
}

const registrationLabels: Record<string, string> = {
  unverified: "Email unverified", pending: "Pending approval", approved: "Approved", rejected: "Rejected",
}

export function Registrations() {
  const listing = useListing()
  const result = useResource<Page>(listing.url("/auth/registrations"), listing.version)
  const [selected, setSelected] = useState<{ row: Row; decision: "approved" | "rejected" }>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")

  async function review() {
    if (!selected) return
    setBusy(true)
    setError("")
    try {
      await authRequest("registrations/" + selected.row.id, "PUT", { decision: selected.decision })
      setNotice(selected.decision === "approved" ? "Registration approved with the Viewer role." : "Registration rejected.")
      setSelected(undefined)
      listing.refresh()
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The decision could not be saved.")
      listing.refresh()
    } finally {
      setBusy(false)
    }
  }

  return <Section title="Registration approvals">
    <Search value={listing.q} onChange={listing.search} />
    {notice && <p role="status">{notice}</p>}
    {selected && <Card><CardContent className={panel}>
      <p>{selected.decision === "approved" ? "Approve" : "Reject"} the registration for <strong>{String(selected.row.username)}</strong>?</p>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button className={secondaryStyle} disabled={busy} onClick={() => void review()}>
          {busy ? "Saving…" : selected.decision === "approved" ? "Confirm approval" : "Confirm rejection"}
        </button>
        <button className={secondaryStyle} disabled={busy} onClick={() => setSelected(undefined)}>Cancel</button>
      </div>
    </CardContent></Card>}
    <Listing result={result} label="Registration requests" identity="id" page={listing.page} onPage={listing.setPage}
      retry={listing.refresh} columns={[
        ...labelColumns(["full_name", "Full name"], ["username", "Username"], ["email", "Email"]),
        { key: "registration_status", title: "Status", render: (row) =>
          row.registration_status === "approved" && !row.active ? "Approved · Disabled" : registrationLabels[String(row.registration_status)] },
        { key: "created_at", title: "Registered", render: (row) => new Date(String(row.created_at)).toLocaleDateString() },
        { key: "reviewed_at", title: "Reviewed", render: (row) =>
          row.reviewed_at ? new Date(String(row.reviewed_at)).toLocaleDateString() : "—" },
      ]} actions={(row) => row.registration_status === "pending" && <div className="flex flex-wrap gap-2">
        {(["approved", "rejected"] as const).map((decision) => <button key={decision} className={secondaryStyle}
          disabled={busy} onClick={() => { setError(""); setNotice(""); setSelected({ row, decision }) }}>
          {decision === "approved" ? "Approve" : "Reject"}
        </button>)}
      </div>} />
  </Section>
}
