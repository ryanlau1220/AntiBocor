import { Link } from '@tanstack/react-router'
import type { LucideIcon } from 'lucide-react'
import { FileCheck, Fingerprint, Network, ShieldCheck, Sparkles } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Spinner } from '@/components/ui/spinner'
import type { AgentReview, Role, RoleId } from '@/lib/incident-agents'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'
import type { ViewFinding } from './findings'
const icons: Record<RoleId, LucideIcon> = { audit: FileCheck, forensics: Fingerprint, impact: Network, recovery: ShieldCheck }
const sources = { 'prepared-ai': 'prepared', 'cached-ai': 'cached', 'live-ai': 'live', 'test-fixture': 'fixture' } as const
type Props = { roles: Role[]; reviews: Record<string, AgentReview>; views: Record<string, ViewFinding>; reviewing: string; aiReady: boolean; blocked: boolean; reviewError: string; onReview: () => void; onCancel: () => void }
/** One card per specialist: identity, execution state, findings as they become available and the source of any AI recommendation. */
export function SpecialistPanel({ roles, reviews, views, reviewing, aiReady, blocked, reviewError, onReview, onCancel }: Props) {
  const t = useT().command.specialists
  return <section className="space-y-3">
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div><h2 className="font-display text-2xl">{t.title}</h2><p className="max-w-2xl text-sm text-ink-soft">{t.line}</p></div>
      <div className="flex flex-wrap items-center gap-2">
        {aiReady ? <Button variant="outline" disabled={blocked || !roles.some(r => r.facts.length)} onClick={onReview}><Sparkles /> {t.runReview}</Button> : <Link to="/studio" search={{ objective: undefined }} className="text-sm underline">{t.prepareAi}</Link>}
        {reviewing && <Button variant="outline" onClick={onCancel}>{t.cancel}</Button>}
      </div>
    </div>
    {reviewError && <p className="text-sm text-uncertain"><span lang="en">{reviewError}</span> — {t.reviewKept}</p>}
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">{roles.map((role, i) => {
      const Icon = icons[role.id]
      const review = reviews[role.id]
      const state = reviewing === role.id ? 'running' : role.facts.length ? 'done' : 'idle'
      const findings = review ? [...role.facts].sort((a, b) => Number(b.id === review.focus) - Number(a.id === review.focus)) : role.facts
      const source = review ? t.sources[sources[review.source]] : role.facts.length ? t.sources.deterministic : null
      return <article key={role.id} aria-label={t.names[role.id]} className={cn('flex flex-col border bg-sheet p-4', state === 'idle' ? 'border-rule' : 'border-verified/40')}>
        <div className="flex items-center justify-between gap-2">
          <span className={cn('grid size-9 place-items-center rounded-full border', state === 'idle' ? 'border-rule text-ink-soft' : 'border-verified bg-verified-soft text-verified')}>{state === 'running' ? <Spinner className="size-4" /> : <Icon aria-hidden="true" className="size-5" />}</span>
          <span className="font-mono text-[10px] uppercase text-ink-soft">{source ?? t.states.idle}</span>
        </div>
        <h3 className="mt-3 font-display text-xl">{t.names[role.id]}</h3>
        <p className="text-xs text-ink-soft">{t.missions[role.id]}</p>
        <p className="mt-1 font-mono text-[10px] uppercase text-muted-foreground">{t.states[state]}</p>
        {findings.map((f, n) => {
          const view = views[f.id] ?? f
          return <div key={f.id} className={cn('rise mt-3 border-t pt-2', review?.focus === f.id && 'border-verified')} style={{ animationDelay: `${(i + n) * 90}ms` }}>
            <p className="text-sm font-semibold">{view.label}</p><p className="mt-1 text-xs text-ink-soft">{view.detail}</p>
            {review?.focus === f.id && <p className="mt-1 text-xs text-verified">{t.prioritized}</p>}
          </div>
        })}
        {review && <div className="rise mt-4 border-t border-verified/40 bg-verified-soft p-3">
          <p className="eyebrow">{t.recommendation}</p>
          <p className="mt-1 text-sm font-semibold">{(t.actions as Record<string, string>)[review.action] ?? review.action}</p>
          <p className="mt-1 text-xs text-ink-soft">{t.supporting}: {review.supporting.map(id => views[id]?.label).filter(Boolean).join(' · ')}</p>
        </div>}
      </article>
    })}</div>
  </section>
}
