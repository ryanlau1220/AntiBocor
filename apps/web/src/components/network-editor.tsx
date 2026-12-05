import { BatchIcon, CentreIcon, NetworkSheetIcon, RemoveIcon, ReserveIcon, VaultIcon } from '@/components/icons'
import { Spinner } from '@/components/ui/spinner'
import { useId, useRef, useState } from 'react'
import type { Batch, Centre, CsvError, Network, NetworkPreview, StorageSite } from '@/client'
import { DataTable, DocumentSheet, StatusStamp } from '@/components/paper'
import { SampleButton } from '@/components/sample-button'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useT } from '@/lib/i18n'
import { sampleFile } from '@/lib/samples'
import { cn } from '@/lib/utils'
import { NativeSelect } from '@/components/ui/native-select'

/** The editable network: sites, the batches each vault holds, and the centres sitting each batch. */
export type EditableNetwork = {
  storage_sites: StorageSite[]
  batches: Batch[]
}

export type NetworkProblem = { row: string; message: string }

const IDENTIFIER = /^[a-zA-Z0-9_.-]{1,80}$/

/** Mirrors the server's own rules so nothing invalid is ever sent, and the live total is honest. */
export function validateNetwork(network: EditableNetwork): NetworkProblem[] {
  const problems: NetworkProblem[] = []
  const push = (row: string, message: string) => problems.push({ row, message })
  const seen = { site: new Set<string>(), batch: new Set<string>(), centre: new Set<string>() }

  for (const site of network.storage_sites) {
    if (!site.id) push(site.id || 'New site', 'A storage site needs an id')
    else if (!IDENTIFIER.test(site.id)) push(site.id, `Site id "${site.id}" may only use letters, digits, ".", "_" and "-"`)
    else if (seen.site.has(site.id)) push(site.id, `Duplicate site id "${site.id}"`)
    else seen.site.add(site.id)
    if (!site.name.trim()) push(site.id || 'New site', `Site ${site.id || '(new)'} needs a name`)
    if (!site.region.trim()) push(site.id || 'New site', `Site ${site.id || '(new)'} needs a region`)
  }
  const reserveStores = network.storage_sites.filter((s) => s.kind === 'reserve_store')
  if (reserveStores.length !== 1) push('Network', `A network needs exactly one reserve store, found ${reserveStores.length}`)

  const kindOf = new Map(network.storage_sites.map((s) => [s.id, s.kind]))
  for (const batch of network.batches) {
    if (!batch.id) push(batch.id || 'New batch', 'A batch needs an id')
    else if (!IDENTIFIER.test(batch.id)) push(batch.id, `Batch id "${batch.id}" may only use letters, digits, ".", "_" and "-"`)
    else if (seen.batch.has(batch.id)) push(batch.id, `Duplicate batch id "${batch.id}"`)
    else seen.batch.add(batch.id)
    if (!batch.name.trim()) push(batch.id || 'New batch', `Batch ${batch.id || '(new)'} needs a name`)
    const kind = kindOf.get(batch.storage_site_id)
    if (!kind) push(batch.id || 'New batch', `Batch ${batch.id || '(new)'} points at unknown site "${batch.storage_site_id}"`)
    else if (kind !== 'vault') push(batch.id || 'New batch', `Batch ${batch.id || '(new)'} must sit at a vault, not the reserve store`)
    if (!batch.centres.length) push(batch.id || 'New batch', `Batch ${batch.id || '(new)'} needs at least one centre`)
    for (const centre of batch.centres) {
      const where = `${batch.id || '(new batch)'}, ${centre.id || '(new centre)'}`
      if (!centre.id) push(where, 'A centre needs an id')
      else if (!IDENTIFIER.test(centre.id)) push(where, `Centre id "${centre.id}" may only use letters, digits, ".", "_" and "-"`)
      else if (seen.centre.has(centre.id)) push(where, `Duplicate centre id "${centre.id}"`)
      else seen.centre.add(centre.id)
      if (!centre.name.trim()) push(where, `Centre ${centre.id || '(new)'} needs a name`)
      if (!Number.isFinite(centre.candidate_count) || centre.candidate_count < 0) push(where, `Centre ${centre.id || '(new)'} needs a candidate count of zero or more`)
    }
  }
  return problems
}

export function networkTotals(network: EditableNetwork) {
  const centres = network.batches.reduce((n, b) => n + b.centres.length, 0)
  const candidates = network.batches.reduce((n, b) => n + b.centres.reduce((m, c) => m + c.candidate_count, 0), 0)
  return { sites: network.storage_sites.length, batches: network.batches.length, centres, candidates }
}

export function totalCandidates(network: EditableNetwork) {
  return network.batches.reduce((n, b) => n + b.centres.reduce((m, c) => m + c.candidate_count, 0), 0)
}

const nextId = (taken: string[], base: string) => {
  let n = taken.length + 1
  while (taken.includes(`${base}-${n}`)) n += 1
  return `${base}-${n}`
}

type Props = {
  network: EditableNetwork
  onChange: (network: EditableNetwork) => void
  problems: NetworkProblem[]
  reserveSiteId: string | null
}

export function NetworkEditor({ network, onChange, problems, reserveSiteId }: Props) {
  const t = useT()
  const reserve = network.storage_sites.find((s) => s.kind === 'reserve_store')

  const setSite = (index: number, patch: Partial<StorageSite>) => {
    const storage_sites = network.storage_sites.map((s, i) => (i === index ? { ...s, ...patch } : s))
    onChange({ ...network, storage_sites })
  }
  const removeSite = (index: number) => {
    const removed = network.storage_sites[index]
    const storage_sites = network.storage_sites.filter((_, i) => i !== index)
    // Batches cannot survive their site; drop them with it, as the backend would reject them.
    const batches = network.batches.filter((b) => b.storage_site_id !== removed.id)
    onChange({ ...network, storage_sites, batches })
  }
  const addSite = () => {
    const site: StorageSite = { id: nextId(network.storage_sites.map((s) => s.id), 'site'), name: '', kind: 'vault', region: '' }
    onChange({ ...network, storage_sites: [...network.storage_sites, site] })
  }

  const setBatch = (index: number, patch: Partial<Batch>) => {
    const batches = network.batches.map((b, i) => (i === index ? { ...b, ...patch } : b))
    onChange({ ...network, batches })
  }
  const removeBatch = (index: number) => {
    const batches = network.batches.filter((_, i) => i !== index)
    onChange({ ...network, batches })
  }
  const addBatch = () => {
    const vaults = network.storage_sites.filter((s) => s.kind === 'vault')
    const batch: Batch = { id: nextId(network.batches.map((b) => b.id), 'batch'), name: '', storage_site_id: vaults[0]?.id ?? '', centres: [] }
    onChange({ ...network, batches: [...network.batches, batch] })
  }

  const setCentre = (batchIndex: number, centreIndex: number, patch: Partial<Centre>) => {
    const batches = network.batches.map((b, i) => (i === batchIndex ? { ...b, centres: b.centres.map((c, j) => (j === centreIndex ? { ...c, ...patch } : c)) } : b))
    onChange({ ...network, batches })
  }
  const removeCentre = (batchIndex: number, centreIndex: number) => {
    const batches = network.batches.map((b, i) => (i === batchIndex ? { ...b, centres: b.centres.filter((_, j) => j !== centreIndex) } : b))
    onChange({ ...network, batches })
  }
  const addCentre = (batchIndex: number) => {
    const batches = network.batches.map((b, i) => {
      if (i !== batchIndex) return b
      const id = nextId(b.centres.map((c) => c.id), 'centre')
      return { ...b, centres: [...b.centres, { id, name: '', candidate_count: 0 }] }
    })
    onChange({ ...network, batches })
  }

  const siteOptions = network.storage_sites.map((s) => ({ value: s.id, label: s.name || s.id, kind: s.kind }))
  const vaultOptions = siteOptions.filter((o) => o.kind === 'vault')

  return (
    <div className="space-y-6">
      <DocumentSheet
        title="Storage sites"
        folio={<><span>{network.storage_sites.length} {network.storage_sites.length === 1 ? 'site' : 'sites'}</span><span>1 reserve store</span></>}
        actions={<Button variant="outline" size="sm" onClick={addSite}><VaultIcon aria-hidden="true" /> Add site</Button>}
      >
        <DataTable label="Storage sites">
          <TableHeader>
            <TableRow>
              <TableHead className="w-[18%] min-w-28">ID</TableHead>
              <TableHead className="w-[26%] min-w-32">Name</TableHead>
              <TableHead className="w-[16%] min-w-28">Kind</TableHead>
              <TableHead className="w-[22%] min-w-28">Region</TableHead>
              <TableHead className="w-[18%] min-w-36 text-right">Batches held</TableHead>
              <TableHead className="w-10" aria-label="Remove" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {network.storage_sites.map((site, index) => (
              <TableRow key={site.id || `site-${index}`} className={cn(site.kind === 'reserve_store' && 'bg-muted/30')}>
                <TableCell><CellInput value={site.id} label={`Id of ${site.name || 'storage site'}`} onChange={(id) => setSite(index, { id })} /></TableCell>
                <TableCell><CellInput value={site.name} label={`Name of ${site.id || 'storage site'}`} onChange={(name) => setSite(index, { name })} /></TableCell>
                <TableCell>
                  <Label className="sr-only" htmlFor={`kind-${index}`}>Kind of {site.id || 'storage site'}</Label>
                  <NativeSelect
                    id={`kind-${index}`}
                    className="min-w-28"
                    value={site.kind}
                    onChange={(e) => setSite(index, { kind: e.target.value as StorageSite['kind'] })}
                  >
                    <option value="vault">Vault</option>
                    <option value="reserve_store">Reserve store</option>
                  </NativeSelect>
                </TableCell>
                <TableCell><CellInput value={site.region} label={`Region of ${site.name || site.id}`} onChange={(region) => setSite(index, { region })} /></TableCell>
                <TableCell>
                  <div className="flex items-center justify-end gap-2">
                    {site.id === reserveSiteId && <StatusStamp tone="neutral"><ReserveIcon aria-hidden="true" /> Reserve</StatusStamp>}
                    <span className="text-sm tabular-nums text-ink-soft">
                      {site.kind === 'vault' ? network.batches.filter((b) => b.storage_site_id === site.id).length : <><ReserveIcon className="inline size-4" aria-hidden="true" /><span className="sr-only">{t.network.sealed}</span></>}
                    </span>
                  </div>
                </TableCell>
                <TableCell>
                  <Button variant="ghost" size="icon-sm" aria-label={`Remove ${site.name || site.id}`} disabled={network.storage_sites.length <= 1} onClick={() => removeSite(index)}>
                    <RemoveIcon aria-hidden="true" />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </DataTable>
        <div className="px-5 pb-4 pt-3">
          <p className="text-xs text-muted-foreground">
            {reserve
              ? <>The reserve store <span className="font-mono">{reserve.id}</span> holds sealed papers apart from every batch. Exactly one site must be the reserve store.</>
              : "No reserve store yet. Set one site's kind to Reserve store."}
          </p>
        </div>
      </DocumentSheet>

      <DocumentSheet
        title="Batches & centres"
        folio={<><span>{network.batches.length} {network.batches.length === 1 ? 'batch' : 'batches'}</span><span>{totalCandidates(network).toLocaleString('en-MY')} candidates</span></>}
        actions={<Button variant="outline" size="sm" onClick={addBatch} disabled={!vaultOptions.length}><BatchIcon aria-hidden="true" /> Add batch</Button>}
      >
        <DataTable label="Batches and centres">
          <TableHeader>
            <TableRow>
              <TableHead className="w-[16%] min-w-28">ID</TableHead>
              <TableHead className="w-[22%] min-w-32">Name</TableHead>
              <TableHead className="w-[18%] min-w-32">Vault</TableHead>
              <TableHead className="min-w-[26rem]">Centres</TableHead>
              <TableHead className="w-24 text-right">Total</TableHead>
              <TableHead className="w-10" aria-label="Remove" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {network.batches.map((batch, index) => (
              <TableRow key={batch.id || `batch-${index}`}>
                <TableCell><CellInput value={batch.id} label={`Id of ${batch.name || 'batch'}`} onChange={(id) => setBatch(index, { id })} /></TableCell>
                <TableCell><CellInput value={batch.name} label={`Name of ${batch.id || 'batch'}`} onChange={(name) => setBatch(index, { name })} /></TableCell>
                <TableCell>
                  <Label className="sr-only" htmlFor={`vault-${index}`}>Vault of {batch.id || 'batch'}</Label>
                  <NativeSelect
                    id={`vault-${index}`}
                    className="min-w-32"
                    value={batch.storage_site_id}
                    onChange={(e) => setBatch(index, { storage_site_id: e.target.value })}
                  >
                    {vaultOptions.length
                      ? vaultOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)
                      : <option value={batch.storage_site_id}>{batch.storage_site_id || 'No vault yet'}</option>}
                  </NativeSelect>
                </TableCell>
                <TableCell className="whitespace-normal">
                  <ul className="space-y-2">
                    {batch.centres.map((centre, centreIndex) => (
                      <li key={centre.id || `centre-${centreIndex}`} className="grid grid-cols-[7rem_minmax(0,1fr)_6rem_2.5rem] items-center gap-2">
                        <CellInput value={centre.id} label={`Id of ${centre.name || 'centre'}`} onChange={(id) => setCentre(index, centreIndex, { id })} />
                        <CellInput value={centre.name} label={`Name of ${centre.id || 'centre'}`} onChange={(name) => setCentre(index, centreIndex, { name })} />
                        <Input
                          type="number"
                          min={0}
                          className="h-10 tabular-nums"
                          aria-label={`Candidates at ${centre.name || centre.id}`}
                          value={centre.candidate_count}
                          onChange={(e) => setCentre(index, centreIndex, { candidate_count: e.target.value === '' ? 0 : Number(e.target.value) })}
                        />
                        <Button variant="ghost" size="icon-sm" aria-label={`Remove centre ${centre.name || centre.id}`} onClick={() => removeCentre(index, centreIndex)}>
                          <RemoveIcon aria-hidden="true" />
                        </Button>
                      </li>
                    ))}
                    <li>
                      <Button variant="ghost" size="sm" onClick={() => addCentre(index)}><CentreIcon aria-hidden="true" /> Add centre</Button>
                    </li>
                  </ul>
                </TableCell>
                <TableCell className="text-right font-mono text-xs tabular-nums">
                  {batch.centres.reduce((n, c) => n + c.candidate_count, 0).toLocaleString('en-MY')}
                </TableCell>
                <TableCell>
                  <Button variant="ghost" size="icon-sm" aria-label={`Remove batch ${batch.name || batch.id}`} onClick={() => removeBatch(index)}>
                    <RemoveIcon aria-hidden="true" />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
            {!network.batches.length && (
              <TableRow>
                <TableCell colSpan={6} className="py-6 text-center text-sm text-muted-foreground">
                  No batches yet. Add a batch, give it a vault, then list the centres sitting it.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </DataTable>
      </DocumentSheet>

      {problems.length > 0 && (
        <div role="alert" className="rounded-lg border border-compromise/40 bg-compromise-soft p-5">
          <p className="eyebrow mb-2">Resolve before saving</p>
          <ul className="space-y-1 text-sm text-compromise">
            {problems.map((p, i) => (
              <li key={i} className="font-mono text-xs"><span className="font-sans text-compromise">{p.row}</span> <span className="text-ink-soft">{p.message}</span></li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

/** A borderless input that reads as table text until focused. */
function CellInput({ value, label, onChange }: { value: string; label: string; onChange: (value: string) => void }) {
  return (
    <Input
      value={value}
      aria-label={label}
      className="h-10 border-transparent bg-transparent px-2 focus-visible:border-input"
      onChange={(e) => onChange(e.target.value)}
    />
  )
}

// ---------------------------------------------------------------------------
// CSV import

type CsvProps = {
  scenarioId: string
  onApply: (network: EditableNetwork) => void
  disabled?: boolean
}

/** Import a network from CSV: nothing changes until the preview is applied. */
export function NetworkCsvImport({ scenarioId, onApply, disabled }: CsvProps) {
  const t = useT()
  const inputId = useId()
  const fileInput = useRef<HTMLInputElement>(null)
  const [fileName, setFileName] = useState('')
  const [preview, setPreview] = useState<NetworkPreview | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const previewFile = async (file: File) => {
    setPending(true)
    setError(null)
    setPreview(null)
    setFileName(file.name)
    try {
      const body = new FormData()
      body.append('file', file)
      const response = await fetch(`/api/scenarios/${scenarioId}/network/csv-preview`, { method: 'POST', body })
      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        throw new Error(typeof data.detail === 'string' ? data.detail : `Preview failed (${response.status})`)
      }
      setPreview(await response.json() as NetworkPreview)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Preview failed')
    } finally {
      setPending(false)
    }
  }

  const errors = preview?.errors ?? []
  const ok = preview !== null && errors.length === 0 && preview.network !== null

  return (
    <DocumentSheet
      title="Import from CSV"
      folio={<SampleButton label={t.sample.network} icon={NetworkSheetIcon} disabled={disabled} onClick={async () => previewFile(await sampleFile('/api/network-csv/sample'))} />}
    >
      <div className="px-5 py-4">
        <div className="flex flex-wrap items-center gap-3">
          <input
            ref={fileInput}
            id={inputId}
            type="file"
            aria-label="CSV file"
            tabIndex={-1}
            accept=".csv,text/csv"
            className="sr-only"
            disabled={disabled}
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) void previewFile(file)
            }}
          />
          <Button variant="outline" size="sm" disabled={disabled || pending} onClick={() => fileInput.current?.click()}>
            {pending ? <Spinner /> : <NetworkSheetIcon aria-hidden="true" />} {pending ? 'Checking' : 'Choose CSV file'}
          </Button>
          {fileName && <span className="font-mono text-xs text-ink-soft" role="status">{pending ? 'Reading' : 'Checked'}: {fileName}</span>}
        </div>

        {error && (
          <p role="alert" className="mt-3 text-sm text-compromise">{error}</p>
        )}

        {preview && (
          <div className="mt-4 space-y-4">
            <div className="grid grid-cols-2 gap-3 border-t pt-3 sm:grid-cols-4">
              <SummaryCount label="Storage sites" value={preview.storage_sites} />
              <SummaryCount label="Batches" value={preview.batches} />
              <SummaryCount label="Centres" value={preview.centres} />
              <SummaryCount label="Candidates" value={preview.candidates} />
            </div>

            {errors.length > 0 ? (
              <div role="alert" className="rounded border border-compromise/40 bg-compromise-soft p-4">
                <p className="eyebrow mb-2 text-compromise">{errors.length} {errors.length === 1 ? 'problem' : 'problems'}, nothing has been applied</p>
                <ul className="min-w-0 space-y-2 text-sm text-compromise">
                  {errors.map((e, i) => <CsvErrorRow key={i} error={e} />)}
                </ul>
              </div>
            ) : (
              <div className="flex flex-wrap items-center gap-3">
                <StatusStamp tone="verified">All rows clean</StatusStamp>
                <Button size="sm" disabled={disabled} onClick={() => { if (preview.network) onApply(preview.network) }}>
                  Apply network to the editor
                </Button>
              </div>
            )}
          </div>
        )}
      </div>
    </DocumentSheet>
  )
}

function SummaryCount({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <p className="numeral text-2xl text-ink">{value.toLocaleString('en-MY')}</p>
      <p className="text-xs uppercase tracking-wide text-muted-foreground">{label}</p>
    </div>
  )
}

function CsvErrorRow({ error }: { error: CsvError }) {
  const where = [error.row !== null ? `row ${error.row}` : null, error.field].filter(Boolean).join(', ')
  return (
    <li className="font-mono text-xs [overflow-wrap:anywhere]">
      {where && <span className="font-sans font-semibold">{where}: </span>}
      {error.message}
    </li>
  )
}
