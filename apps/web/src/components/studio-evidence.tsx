import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, GitCompare, Quote, Check, X } from 'lucide-react'
import { useState } from 'react'
import type { Draft, RetrievedChunk, Revision, RevisionDiff } from '@/client'
import { DraftStatus } from '@/components/draft-editor'
import { DocumentSheet, Empty, Folio, Meta, Rule } from '@/components/paper'
import { Button } from '@/components/ui/button'
import { api, useAction, type Draft as ApiDraft, type QuestionFamily } from '@/lib/api'
import { useLocale } from '@/lib/i18n'
import { cn } from '@/lib/utils'

/** Validation evidence of the current revision: every check with the failing fields highlighted. */
export function ValidationEvidence({ draft, revision }: { draft: Draft; revision: Revision }) {
  const failing = new Map(revision.validation.checks.filter((c) => !c.passed).map((c) => [c.name, c.detail]))
  const intent = draft.attempts.filter((attempt) => attempt.kind === 'intent').slice(-1)[0]?.proposal
  return (
    <section aria-labelledby="studio-evidence" className="paper-sheet">
      <h2 id="studio-evidence" className="px-5 pt-4 pb-3 font-display text-title-3 font-medium text-ink">Validation evidence</h2>
      <Rule />
      <div className="px-5 py-4">
        {draft.brief && <div className="mb-4 border-l-2 border-rule pl-3 text-sm">
          <p className="eyebrow">Examiner brief</p>
          <p className="mt-1 text-ink">{draft.brief}</p>
          {revision.family && <p className="mt-2 text-xs text-ink-soft">Target: {revision.family.quantities.find((quantity) => quantity.role === 'target')?.label.en ?? revision.family.unknown}</p>}
          {typeof intent?.reason === 'string' && <p className="mt-1 text-xs text-ink-soft">Model interpretation: {intent.reason}</p>}
        </div>}
        <p className="mb-3 font-mono text-[11px] text-ink-soft">
          <Meta>
            <span>v{revision.version}</span>
            <span>{revision.validation.valid ?? <Empty />} of {revision.validation.checked ?? <Empty />} instances valid</span>
            {revision.validation.combinations !== null && <span>{revision.validation.combinations} combinations</span>}
          </Meta>
        </p>
        <ul className="space-y-1">
          {revision.validation.checks.map((check) => (
            <li key={check.name} className={cn('flex items-baseline justify-between gap-3 rounded-sm px-2 py-1 text-sm', check.passed ? 'text-ink-soft' : 'bg-compromise-soft text-compromise')}>
              <span className="font-mono text-[11px] uppercase">{check.name}</span>
              <span className={cn('font-mono text-[10px]', check.passed ? 'text-verified' : 'text-compromise')}>{check.passed ? 'pass' : 'fail'}</span>
            </li>
          ))}
        </ul>
        {failing.size > 0 && (
          <div className="mt-4 space-y-2 border-t pt-3">
            <p className="eyebrow">Failing fields</p>
            <ul className="space-y-1 text-sm text-compromise">
              {[...failing.entries()].map(([name, detail]) => <li key={name}>{detail}</li>)}
            </ul>
          </div>
        )}
        {(revision.validation.flags ?? []).length > 0 && (
          <div className="mt-4 space-y-2 border-t pt-3">
            <p className="eyebrow">Flags for the examiner</p>
            <ul className="space-y-1 text-sm text-uncertain">
              {(revision.validation.flags ?? []).map((flag) => <li key={`${flag.name}:${flag.detail}`}><span className="font-mono text-[10.5px]">{flag.name}</span> {flag.detail}</li>)}
            </ul>
          </div>
        )}
      </div>
    </section>
  )
}

/** Source citations of the draft: the retrieved curriculum chunks behind it. */
export function SourceCitations({ chunks, lexicalOnly = false }: { chunks: RetrievedChunk[]; lexicalOnly?: boolean }) {
  const { locale } = useLocale()
  if (chunks.length === 0) return null
  return (
    <section aria-labelledby="studio-citations" className="paper-sheet">
      <h2 id="studio-citations" className="flex items-center gap-2 px-5 pt-4 pb-3 font-display text-title-3 font-medium text-ink"><Quote className="size-4" aria-hidden="true" /> Source citations</h2>
      {lexicalOnly && <p className="px-5 pb-3 text-xs text-ink-soft">{locale === 'ms' ? 'Carian semantik tidak tersedia; bahagian yang dipetakan disusun mengikut teks.' : 'Semantic retrieval unavailable; mapped sections ranked by text.'}</p>}
      <Rule />
      <ol className="divide-y">
        {chunks.map((chunk) => (
          <li key={chunk.chunk_id} className="px-5 py-3">
            <p className="font-mono text-[10.5px] text-ink-soft">
              <Meta>
                {chunk.heading}
                {chunk.code}
                {chunk.page !== null && `p. ${chunk.page}`}
              </Meta>
            </p>
            <p className="mt-1 text-sm leading-snug text-ink">{chunk.excerpt}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}

/** Revision history with a compare link; the diff renders as a list of changed fields. */
export function RevisionHistory({ draft, selected }: { draft: Draft; selected?: boolean }) {
  const [base, setBase] = useState<number>()
  const versions = draft.revisions.map((r) => r.version)
  const compareBase = base ?? Math.max(1, Math.max(...versions) - 1)
  const head = Math.max(...versions)
  const diff = useQuery({
    queryKey: ['draft-diff', draft.id, compareBase, head],
    queryFn: () => api<RevisionDiff>(`/drafts/${draft.id}/compare?base=${compareBase}&head=${head}`),
    enabled: selected && versions.length > 1,
    retry: false,
  })
  return (
    <section aria-labelledby="studio-history" className="paper-sheet">
      <h2 id="studio-history" className="px-5 pt-4 pb-3 font-display text-title-3 font-medium text-ink">Revision history</h2>
      <Rule />
      <div className="px-5 py-4">
        <ol className="space-y-1">
          {[...draft.revisions].reverse().map((r) => (
            <li key={r.version} className="flex items-baseline justify-between gap-3 text-xs text-ink-soft">
              <span>
                <button type="button" onClick={() => setBase(r.version)} aria-pressed={r.version === compareBase} title="Compare from this version"
                  className={cn('rounded-sm px-1 font-mono text-[11px] hover:bg-muted', r.version === compareBase && 'bg-muted text-ink')}>
                  v{r.version}
                </button>
                {' '}<Meta>{r.author}{r.validation.passed ? <span className="text-verified">passes</span> : <span className="text-compromise">fails</span>}{r.notes.length > 0 && r.notes.join('; ')}</Meta>
              </span>
              <Folio>{r.validation.checks.filter((c) => !c.passed).length} failed</Folio>
            </li>
          ))}
        </ol>
        {versions.length > 1 && (
          <div className="mt-3 border-t pt-3">
            <p className="eyebrow mb-1"><GitCompare className="inline size-3 align-[-1px]" aria-hidden="true" /> v{compareBase} <ArrowRight className="inline size-3 align-[-1px]" aria-hidden="true" /> v{head}</p>
            {diff.isError && <p role="alert" className="text-sm text-compromise">{diff.error.message}</p>}
            {diff.isPending && <p className="text-sm text-muted-foreground">Comparing revisions</p>}
            {diff.data && (diff.data.changes.length === 0
              ? <p className="text-sm text-muted-foreground">No field changed.</p>
              : <ul className="space-y-1 text-sm">
                  {diff.data.changes.map((change) => (
                    <li key={change.field} className="font-mono text-[11px]">
                      <span className="text-ink">{change.field}</span>{' '}
                      <span className="text-compromise">− {formatValue(change.before)}</span>{' '}
                      <span className="text-verified">+ {formatValue(change.after)}</span>
                    </li>
                  ))}
                </ul>)}
            {diff.data && diff.data.checks.length > 0 && (
              <ul className="mt-2 space-y-0.5">
                {diff.data.checks.map((change) => (
                  <li key={change.name} className="font-mono text-[10.5px] text-ink-soft">
                    {change.name}: {formatCheck(change.before)} <ArrowRight className="inline size-3 align-[-1px]" aria-hidden="true" /> {formatCheck(change.after)}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </section>
  )
}

function formatValue(value: unknown) {
  if (value === null || value === undefined) return <Empty />
  const text = typeof value === 'object' ? JSON.stringify(value) : String(value)
  return <span className="inline-block max-w-[28ch] truncate align-bottom" title={text}>{text}</span>
}

function formatCheck(value: boolean | null) {
  if (value === null) return <Empty />
  return value ? 'pass' : 'fail'
}

/** Approve / reject actions, offered only when the current revision passes its checks. */
export function ApprovalActions({ draft, unsaved = false }: { draft: Draft; unsaved?: boolean }) {
  const revision = draft.revisions[draft.revisions.length - 1]
  const passing = draft.status === 'validated'
  const client = useQueryClient()
  // Approving changes the family library and inventory capacity, so those caches refresh with the scenario.
  const refreshLibrary = () => { void client.invalidateQueries({ queryKey: ['families'] }) }
  const approve = useAction<QuestionFamily>((f) => 'Family approved for compilation')
  const reject = useAction<ApiDraft>('Draft rejected')
  const busy = approve.isPending || reject.isPending
  const open = draft.status === 'validated' || draft.status === 'failed'
  return (
    <DocumentSheet as="section" title="Decision" folio={<DraftStatus status={draft.status} />}>
      <div className="space-y-3 px-5 py-4">
        {passing ? (
          <p className="text-sm text-ink-soft">Version {revision.version} passes every check. Approval is simulated, not authenticated.</p>
        ) : (
          <p className="text-sm text-ink-soft">The current revision {draft.status === 'failed' ? 'fails checks: fix the failing fields before approving' : 'has already been decided'}.</p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button disabled={!passing || busy || unsaved} onClick={() => approve.mutate({ path: `/drafts/${draft.id}/approve`, body: { version: revision.version } }, { onSuccess: refreshLibrary })}><Check aria-hidden="true" /> Approve family</Button>
          {open && <Button variant="ghost" disabled={busy} onClick={() => reject.mutate({ path: `/drafts/${draft.id}/reject` }, { onSuccess: refreshLibrary })}><X aria-hidden="true" /> Reject</Button>}
        </div>
        {unsaved && <p className="text-sm text-ink-soft">Save and re-check edits before approval.</p>}
      </div>
    </DocumentSheet>
  )
}
