import { createFileRoute, Link } from '@tanstack/react-router'
import { Meta } from '@/components/paper'
import { Atlas, type Selection } from '@/components/atlas'
import { AtlasInspector, HeadlineBand } from '@/components/atlas-inspector'
import { VaultIcon } from '@/components/icons'
import { Loading, PageTitle } from '@/components/page'
import { nf, scopeLabel, timeAgo, useAction, useScenario, type Incident } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { useState } from 'react'

export const Route = createFileRoute('/')({ component: ControlRoom })

const statusText: Record<Incident['status'], string> = { uploaded: 'Evidence received', investigating: 'Under investigation', confirmed: 'Scope confirmed', planned: 'Recovery planned', resolved: 'Resolved' }

function ControlRoom() {
  const t = useT()
  const [selection, setSelection] = useState<Selection>(null)
  const { data } = useScenario()
  const compileIsolated = useAction('Isolated papers compiled')
  const compileShared = useAction('Shared-paper baseline compiled')
  if (!data) return <Loading />
  const busy = compileIsolated.isPending || compileShared.isPending
  // A resolved incident no longer describes live exposure: the atlas shows the papers now in force.
  const latest = [...data.incidents].reverse().find((i) => i.impact && i.status !== 'resolved' && i.compilation_id === data.compilation?.id)
  const latestConfirmed = [...data.incidents].reverse().find((i) => i.scope)
  return (
    <>
      <PageTitle icon={VaultIcon} title={t.pages.controlRoom} />
      <div className="space-y-6">
        <section className="flex flex-wrap items-center justify-between gap-5 border border-ink bg-ink p-6 text-sheet">
          <div><p className="text-xs font-mono uppercase tracking-widest text-sheet/70">Flagship experience · Synthetic scenario</p><h2 className="mt-2 font-display text-3xl">A local leak need not become a national crisis.</h2><p className="mt-1 text-sm text-sheet/80">Follow the evidence, trace the exposure and authorize a targeted recovery in one guided workspace.</p></div>
          <Link to="/command" className="inline-flex min-h-12 items-center gap-3 rounded-md bg-sheet px-5 py-3 font-semibold text-ink hover:bg-verified-soft">Launch Incident Command <span aria-hidden="true">→</span></Link>
        </section>
        <HeadlineBand
          scenario={data}
          latest={latest ? { id: latest.id, impact: latest.impact! } : undefined}
          busy={busy}
          onCompileIsolated={() => compileIsolated.mutate({ path: '/compile', body: { mode: 'isolated' } })}
          onCompileShared={() => compileShared.mutate({ path: '/compile', body: { mode: 'shared' } })}
        />
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
          <section aria-label="Distribution network">
            <Atlas scenario={data} impact={latest?.impact} selection={selection} onSelect={setSelection} />
          </section>
          <div className="space-y-6">
            <AtlasInspector scenario={data} selection={selection} impact={latest?.impact} latestIncidentId={latestConfirmed?.id} />
            <div className="rounded-lg border bg-card p-5">
              <p className="eyebrow mb-3">{t.atlas.caseLog}</p>
              {data.incidents.length ? (
                <ol className="space-y-3">
                  {[...data.incidents].reverse().slice(0, 6).map((incident) => (
                    <li key={incident.id} className="flex items-start justify-between gap-3 text-sm">
                      <div className="min-w-0">
                        <Link to={incident.scope ? '/recovery' : '/forensics'} search={{ incident: incident.id }} className="font-medium text-ink hover:underline">{incident.evidence[0].filename}</Link>
                        <p className="text-xs text-muted-foreground"><Meta>{statusText[incident.status]}{incident.scope && scopeLabel(incident, data)}{timeAgo(incident.created_at)}</Meta></p>
                      </div>
                      {incident.impact && <span className="font-mono text-xs text-compromise">{nf.format(incident.impact.affected_candidate_count)}</span>}
                    </li>
                  ))}
                </ol>
              ) : <p className="text-sm text-muted-foreground">{t.atlas.noEvidence}</p>}
            </div>
          </div>
        </div>
      </div>
    </>
  )
}
