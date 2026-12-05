import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Spinner } from '@/components/ui/spinner'
import { DistributionIcon, RecordIcon, RefusalIcon, ReserveIcon } from '@/components/icons'
import { createFileRoute, Link } from '@tanstack/react-router'
import { useMemo, useState } from 'react'
import { toast } from 'sonner'
import type { Network } from '@/client'
import { DocumentSheet, StatusStamp } from '@/components/paper'
import { NetworkCsvImport, NetworkEditor, totalCandidates, validateNetwork, type EditableNetwork } from '@/components/network-editor'
import { Loading, PageTitle } from '@/components/page'
import { Button } from '@/components/ui/button'
import { ApiError, nf, useScenario, type Scenario } from '@/lib/api'

export const Route = createFileRoute('/network')({ component: NetworkPage })

function NetworkPage() {
  const { data } = useScenario()
  if (!data) return <Loading />
  // Keyed by scenario so unsaved edits never carry over to another scenario.
  return <NetworkWorkspace key={data.scenario.id} data={data} />
}

/** PUT the network, with the invalidate-and-toast conventions of useAction but the method the endpoint needs. */
function useSaveNetwork(scenarioId: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (network: EditableNetwork) => {
      const response = await fetch(`/api/scenarios/${scenarioId}/network`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ storage_sites: network.storage_sites, batches: network.batches } satisfies Network),
      })
      const body = await response.json().catch(() => ({}))
      if (!response.ok) {
        const detail = (body as { detail?: unknown }).detail
        throw new ApiError(typeof detail === 'string' ? detail : `Request failed (${response.status})`, { detail, status: response.status })
      }
      return body as Network
    },
    onSuccess: (saved) => {
      toast.success(`Network saved: ${saved.storage_sites.length} sites, ${nf.format(saved.batches.reduce((n, b) => n + b.centres.reduce((m, c) => m + c.candidate_count, 0), 0))} candidates`)
      void client.invalidateQueries({ queryKey: ['scenario'] })
    },
  })
}

function NetworkWorkspace({ data }: { data: Scenario }) {
  const issued = data.scenario.issued
  const initial = data.network
  const [network, setNetwork] = useState<EditableNetwork>({ storage_sites: initial.storage_sites, batches: initial.batches })
  const problems = useMemo(() => validateNetwork(network), [network])
  const reserveSiteId = network.storage_sites.find((s) => s.kind === 'reserve_store')?.id ?? null

  const save = useSaveNetwork(data.scenario.id)
  const locked = save.error instanceof ApiError && (save.error.detail as { status?: number } | null)?.status === 409
  const dirty = JSON.stringify(network) !== JSON.stringify(initial)

  const saveNetwork = () => {
    if (problems.length) return
    save.mutate(network)
  }

  return (
    <>
      <PageTitle
        icon={DistributionIcon}
        title="Distribution network"
        actions={
          <div className="flex items-center gap-3">
            {dirty && !problems.length && <StatusStamp tone="uncertain">Unsaved</StatusStamp>}
            <Button size="sm" disabled={issued || problems.length > 0 || save.isPending || !dirty} onClick={saveNetwork}>
              {save.isPending ? <Spinner /> : <RecordIcon aria-hidden="true" />} {save.isPending ? 'Saving' : 'Save network'}
            </Button>
          </div>
        }
      />
      {issued && (
        <div role="alert" className="mb-6 rounded-lg border border-compromise/40 bg-compromise-soft p-5">
          <p className="flex items-center gap-2 font-display text-lg font-medium text-compromise">
            <ReserveIcon aria-hidden="true" /> Papers are issued, so the network is locked
          </p>
          <p className="mt-1 max-w-prose text-sm text-ink-soft">
            Issued papers name this network's batches and centres, so it can no longer be changed. Duplicate the scenario to edit a copy of the network instead.
          </p>
        </div>
      )}
      {locked && !issued && (
        <div role="alert" className="mb-6 rounded-lg border border-compromise/40 bg-compromise-soft p-5">
          <p className="flex items-center gap-2 font-display text-lg font-medium text-compromise">
            <RefusalIcon aria-hidden="true" /> The server refused the change
          </p>
          <p className="mt-1 max-w-prose text-sm text-ink-soft">
            Papers were issued while you were editing, so the network is locked. {save.error instanceof Error ? save.error.message : ''}
          </p>
        </div>
      )}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-6">
          <NetworkEditor network={network} onChange={setNetwork} problems={problems} reserveSiteId={reserveSiteId} />
        </div>
        <aside className="space-y-6 xl:sticky xl:top-4 xl:self-start" aria-label="Network summary and import">
          <DocumentSheet title="Summary">
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 px-5 py-4">
              <SummaryTerm label="Storage sites" value={network.storage_sites.length} />
              <SummaryTerm label="Reserve store" value={reserveSiteId ? 1 : 0} />
              <SummaryTerm label="Batches" value={network.batches.length} />
              <SummaryTerm label="Centres" value={network.batches.reduce((n, b) => n + b.centres.length, 0)} />
              <div className="col-span-2 border-t pt-3">
                <SummaryTerm label="Total candidates" value={totalCandidates(network)} emphasized />
              </div>
            </dl>
          </DocumentSheet>
          <NetworkCsvImport
            scenarioId={data.scenario.id}
            disabled={issued}
            onApply={(previewed) => setNetwork({ storage_sites: previewed.storage_sites, batches: previewed.batches })}
          />
        </aside>
      </div>
    </>
  )
}

function SummaryTerm({ label, value, emphasized }: { label: string; value: number; emphasized?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-2">
      <dt className="text-sm text-ink-soft">{label}</dt>
      <dd className={emphasized ? 'numeral text-3xl text-ink' : 'numeral text-xl text-ink'}>{nf.format(value)}</dd>
    </div>
  )
}
