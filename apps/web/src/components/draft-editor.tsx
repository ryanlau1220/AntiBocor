import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, RefreshCw, Save, X } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { toast } from 'sonner'
import { Question } from '@/components/question'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { api, timeAgo, useAction, type Draft, type FamilyEdit, type Preview, type QuestionFamily, type Revision } from '@/lib/api'
import { cn } from '@/lib/utils'

const statusLabel: Record<Draft['status'], string> = { validated: 'passes checks', failed: 'failed checks', approved: 'approved', rejected: 'rejected' }
const statusTone: Record<Draft['status'], string> = { validated: 'border-ink/40 text-ink', failed: 'border-compromise/40 text-compromise', approved: 'border-verified/50 text-verified', rejected: 'border-compromise/40 text-compromise' }

export function DraftStatus({ status }: { status: Draft['status'] }) {
  return <Badge variant="outline" className={cn('font-mono text-[10px] uppercase', statusTone[status])}>{statusLabel[status]}</Badge>
}

/** Number fields stay text while typing; only whole numbers can be sent. */
type Form = Omit<FamilyEdit, 'parameters'> & { parameters: { name: string; min: string; max: string; step: string }[] }

export function formOf(family: QuestionFamily): Form {
  return {
    stem_ms: family.stem.ms, stem_en: family.stem.en, relation: family.relation,
    parameters: family.parameters.map((p) => ({ name: p.name, min: String(p.min), max: String(p.max), step: String(p.step ?? 1) })),
    derived: (family.derived ?? []).map((d) => ({ name: d.name, expression: d.expression })),
    quantities: family.quantities.map((q) => ({ name: q.name, unit: q.unit ?? null, label_ms: q.label.ms, label_en: q.label.en })),
    distractors: family.kind === 'multiple_choice' ? family.distractors.map((d) => ({ expression: d.expression, rationale_ms: d.rationale.ms, rationale_en: d.rationale.en })) : null,
  }
}

export function editOf(form: Form): FamilyEdit {
  return { ...form, parameters: form.parameters.map((p) => ({ name: p.name, min: Number(p.min), max: Number(p.max), step: Number(p.step) })) }
}

const whole = (value: string) => /^\d+$/.test(value)

/** Examiner review of a draft's current revision: edit, resample, re-check and decide. */
export function DraftEditor({ draft, onEdit }: { draft: Draft; onEdit: (key: string, edit: FamilyEdit | null, changed: boolean) => void }) {
  const revision = draft.revisions[draft.revisions.length - 1]
  const seconds = draft.attempts.reduce((sum, a) => sum + a.latency_ms, 0) / 1000
  return (
    <section aria-label="Examiner review" className="rise rounded-lg border bg-card p-5">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="eyebrow">Examiner review</p>
          <p className="font-mono text-sm text-ink">{draft.family_id} <span className="text-ink">v{revision.version}</span></p>
          <p className="text-xs text-muted-foreground">{draft.attempts.at(-1)?.model} · {draft.attempts.length} attempt{draft.attempts.length === 1 ? '' : 's'} · {seconds.toFixed(1)} s model time</p>
        </div>
        <DraftStatus status={draft.status} />
      </div>
      {revision.family
        ? <FamilyForm key={`${draft.id}:${revision.version}`} draft={draft} revision={revision} family={revision.family} onEdit={onEdit} />
        : <Failures revision={revision} />}
      <ol className="mt-5 space-y-1 border-t pt-3">
        {[...draft.revisions].reverse().map((r) => (
          <li key={r.version} className="text-xs text-ink-soft">
            <span className="font-mono text-ink">v{r.version}</span> · {r.author === 'model' ? draft.attempts.at(-1)?.model : 'examiner'} · {timeAgo(r.at)} · <span className={r.validation.passed ? 'text-verified' : 'text-compromise'}>{r.validation.passed ? 'passes' : 'fails'}</span>
            {r.notes.length > 0 && ` · ${r.notes.join('; ')}`}
          </li>
        ))}
      </ol>
    </section>
  )
}

function Failures({ revision }: { revision: Revision }) {
  const failures = revision.validation.checks.filter((c) => !c.passed)
  if (!failures.length) return null
  return <div><ul className="space-y-1 text-sm text-compromise">{failures.map((c, i) => <li key={i}>{c.detail}</li>)}</ul><p className="mt-3 text-sm text-ink-soft">No editable family was produced. Adjust the brief and draft again.</p></div>
}

function FamilyForm({ draft, revision, family, onEdit }: { draft: Draft; revision: Revision; family: QuestionFamily; onEdit: (key: string, edit: FamilyEdit | null, changed: boolean) => void }) {
  const id = useId()
  const client = useQueryClient()
  const [initial] = useState(() => formOf(family))
  const [form, setForm] = useState(initial)
  const resample = useMutation({ mutationFn: (seed: number) => api<Preview>(`/drafts/${draft.id}/preview`, { ...editOf(form), seed }) })
  const save = useAction<Draft>()
  const approve = useAction<QuestionFamily>((f) => `${f.family_id} approved for compilation`)
  const reject = useAction<Draft>('Draft rejected')
  const open = draft.status === 'validated' || draft.status === 'failed'
  const complete = form.parameters.every((p) => whole(p.min) && whole(p.max) && whole(p.step) && Number(p.step) > 0)
  const changed = JSON.stringify(editOf(form)) !== JSON.stringify(editOf(initial))
  const busy = save.isPending || approve.isPending || reject.isPending
  useEffect(() => { onEdit(`${draft.id}:${revision.version}`, complete ? editOf(form) : null, changed) }, [draft.id, revision.version, form, complete, changed, onEdit])

  function update(change: Partial<Form>) {
    setForm((current) => ({ ...current, ...change }))
    resample.reset()
  }
  function saveRevision() {
    save.mutate({ path: `/drafts/${draft.id}/revisions`, body: { ...editOf(form), version: revision.version } }, {
      onSuccess: (saved) => {
        const latest = saved.revisions[saved.revisions.length - 1]
        const failure = latest.validation.checks.find((c) => !c.passed)
        if (failure) toast.warning(`Version ${latest.version} fails: ${failure.detail}`)
        else toast.success(`Version ${latest.version} passes every check`)
      },
    })
  }
  function approveRevision() {
    // A failed re-check is recorded on the draft, so refresh on failure too.
    // Approval also changes the family library and inventory capacity, so those caches refresh with the scenario.
    approve.mutate({ path: `/drafts/${draft.id}/approve`, body: { version: revision.version } }, {
      onSettled: () => void client.invalidateQueries({ queryKey: ['scenario'] }),
      onSuccess: () => void client.invalidateQueries({ queryKey: ['families'] }),
    })
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-3 md:grid-cols-2">
        {(['stem_ms', 'stem_en'] as const).map((key) => (
          <div key={key} className="space-y-1.5">
            <Label htmlFor={`${id}-${key}`}>{key === 'stem_ms' ? 'Bahasa Melayu' : 'English'}</Label>
            <Textarea id={`${id}-${key}`} value={form[key]} maxLength={600} readOnly={!open} className="text-sm"
              onChange={(e) => update(key === 'stem_ms' ? { stem_ms: e.target.value } : { stem_en: e.target.value })} />
          </div>
        ))}
      </div>
      <div className="grid gap-4 md:grid-cols-[minmax(0,1fr)_auto]">
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor={`${id}-relation`}>Relation <span className="font-normal text-muted-foreground">· unknown {family.unknown}</span></Label>
            <Input id={`${id}-relation`} value={form.relation} maxLength={120} readOnly={!open} onChange={(e) => update({ relation: e.target.value })} className="font-mono" />
          </div>
          {form.derived.map((d, i) => (
            <div key={d.name} className="flex items-center gap-2">
              <Label htmlFor={`${id}-derived-${i}`} className="w-12 shrink-0 justify-end font-mono">{d.name} =</Label>
              <Input id={`${id}-derived-${i}`} value={d.expression} maxLength={120} readOnly={!open} className="font-mono"
                onChange={(e) => update({ derived: form.derived.map((x, j) => (j === i ? { ...x, expression: e.target.value } : x)) })} />
            </div>
          ))}
        </div>
        <table className="h-fit text-sm">
          <thead><tr className="text-[11px] text-muted-foreground"><th /><th className="px-1 font-normal">min</th><th className="px-1 font-normal">max</th><th className="px-1 font-normal">step</th></tr></thead>
          <tbody>
            {form.parameters.map((p, i) => (
              <tr key={p.name}>
                <th scope="row" className="pr-2 text-right font-mono font-normal text-ink">{p.name}</th>
                {(['min', 'max', 'step'] as const).map((field) => (
                  <td key={field} className="p-1">
                    <Input type="number" inputMode="numeric" min={field === 'step' ? 1 : 0} aria-label={`${p.name} ${field}`} aria-invalid={!whole(p[field])} value={p[field]} readOnly={!open}
                      className="h-8 w-20 font-mono" onChange={(e) => update({ parameters: form.parameters.map((x, j) => (j === i ? { ...x, [field]: e.target.value } : x)) })} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <details className="border-t pt-3">
        <summary className="cursor-pointer font-medium text-ink">Quantities and units</summary>
        <div className="mt-3 space-y-4">
          {form.quantities?.map((quantity, i) => (
            <fieldset key={quantity.name} className="grid gap-2 border-l-2 pl-3 sm:grid-cols-2">
              <legend className="font-mono text-xs text-ink">{quantity.name} · {family.quantities[i].role}</legend>
              <div className="grid gap-1"><Label htmlFor={`${id}-quantity-${i}-ms`}>Bahasa Melayu</Label><Input id={`${id}-quantity-${i}-ms`} value={quantity.label_ms} maxLength={80} readOnly={!open} onChange={(e) => update({ quantities: form.quantities!.map((q, j) => j === i ? { ...q, label_ms: e.target.value } : q) })} /></div>
              <div className="grid gap-1"><Label htmlFor={`${id}-quantity-${i}-en`}>English</Label><Input id={`${id}-quantity-${i}-en`} value={quantity.label_en} maxLength={80} readOnly={!open} onChange={(e) => update({ quantities: form.quantities!.map((q, j) => j === i ? { ...q, label_en: e.target.value } : q) })} /></div>
              <div className="grid gap-1 sm:col-span-2"><Label htmlFor={`${id}-quantity-${i}-unit`}>Unit</Label><Input id={`${id}-quantity-${i}-unit`} aria-label={`${quantity.name} unit`} value={quantity.unit ?? ''} readOnly={!open} placeholder="No unit" className="max-w-36 font-mono" onChange={(e) => update({ quantities: form.quantities!.map((q, j) => j === i ? { ...q, unit: e.target.value || null } : q) })} /></div>
            </fieldset>
          ))}
        </div>
      </details>
      {form.distractors && <details className="border-t pt-3">
        <summary className="cursor-pointer font-medium text-ink">Distractors</summary>
        <div className="mt-3 space-y-4">{form.distractors.map((distractor, i) => (
          <fieldset key={i} className="grid gap-2 border-l-2 pl-3 sm:grid-cols-2">
            <legend className="text-xs font-medium text-ink">Distractor {i + 1}</legend>
            <div className="grid gap-1 sm:col-span-2"><Label htmlFor={`${id}-distractor-${i}`}>Expression</Label><Input id={`${id}-distractor-${i}`} value={distractor.expression} maxLength={120} readOnly={!open} className="font-mono" onChange={(e) => update({ distractors: form.distractors!.map((d, j) => j === i ? { ...d, expression: e.target.value } : d) })} /></div>
            {(['ms', 'en'] as const).map((lang) => <div key={lang} className="grid gap-1"><Label htmlFor={`${id}-distractor-${i}-${lang}`}>{lang === 'ms' ? 'Reason · Bahasa Melayu' : 'Reason · English'}</Label><Input id={`${id}-distractor-${i}-${lang}`} value={distractor[`rationale_${lang}`]} maxLength={200} readOnly={!open} onChange={(e) => update({ distractors: form.distractors!.map((d, j) => j === i ? { ...d, [`rationale_${lang}`]: e.target.value } : d) })} /></div>)}
          </fieldset>
        ))}</div>
      </details>}
      <div className="flex flex-wrap items-start gap-3">
        <Button variant="outline" disabled={!complete || resample.isPending} onClick={() => resample.mutate(Math.floor(Math.random() * 2 ** 31))}><RefreshCw /> Resample</Button>
        {open && (
          <>
            <Button variant="outline" disabled={!complete || !changed || busy} onClick={saveRevision}><Save /> Save and re-check</Button>
            <Button disabled={draft.status !== 'validated' || changed || !complete || busy} onClick={approveRevision}><Check /> Approve family</Button>
            <Button variant="ghost" disabled={busy} onClick={() => reject.mutate({ path: `/drafts/${draft.id}/reject` })}><X /> Reject</Button>
          </>
        )}
        <div className="min-w-48 flex-1"><Failures revision={revision} /></div>
      </div>
      {open && <p className="text-xs text-muted-foreground">Check relevance, wording, BM/EN equivalence and difficulty. Approval here is simulated, not authenticated.</p>}
      {resample.error && <p role="alert" className="rounded-md bg-compromise-soft px-3 py-2 text-sm text-compromise">{resample.error.message}</p>}
      {resample.data && (
        <div className="space-y-2">
          <p className="font-mono text-xs text-ink-soft">{resample.data.valid} of {resample.data.checked} valid · {resample.data.distinct_answers} answer{resample.data.distinct_answers === 1 ? '' : 's'}</p>
          {resample.data.samples.map((item) => <div key={item.id} className="paper-sheet p-3"><Question item={item} showAnswer compact /></div>)}
        </div>
      )}
    </div>
  )
}
