import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Meta } from '@/components/paper'
import { RecordIcon } from '@/components/icons'
import { Check, RefreshCw, X } from 'lucide-react'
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
import { useLocale } from '@/lib/i18n'
import { reviewCopy, savedChecks } from '@/lib/studio-copy'

const statusTone: Record<Draft['status'], string> = { validated: 'border-ink/40 text-ink', failed: 'border-compromise/40 text-compromise', approved: 'border-verified/50 text-verified', rejected: 'border-compromise/40 text-compromise' }

export function DraftStatus({ status }: { status: Draft['status'] }) {
  const t = reviewCopy[useLocale().locale]
  const statusLabel: Record<Draft['status'], string> = { validated: t.passedChecks, failed: t.failedChecks, approved: t.approved, rejected: t.rejected }
  return <Badge variant="outline" className={cn('font-mono text-xs uppercase', statusTone[status])}>{statusLabel[status]}</Badge>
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
  const t = reviewCopy[useLocale().locale]
  const revision = draft.revisions[draft.revisions.length - 1]
  return (
    <section aria-label={t.review} className="rise rounded-lg border bg-card p-5">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="eyebrow">{t.review}</p>
          <p className="font-mono text-sm text-ink">v{revision.version}</p>
        </div>
        <DraftStatus status={draft.status} />
      </div>
      {revision.family
        ? <FamilyForm key={`${draft.id}:${revision.version}`} draft={draft} revision={revision} family={revision.family} onEdit={onEdit} />
        : <Failures revision={revision} />}
      <ol className="mt-5 space-y-1 border-t pt-3">
        {[...draft.revisions].reverse().map((r) => (
          <li key={r.version} className="text-xs text-ink-soft">
            <Meta><span className="font-mono text-ink">v{r.version}</span>{r.author === 'model' ? t.model : t.examiner}{timeAgo(r.at)}<span className={r.validation.passed ? 'text-verified' : 'text-compromise'}>{r.validation.passed ? t.passes : t.fails}</span>{r.notes.length > 0 && r.notes.join('; ')}</Meta>
          </li>
        ))}
      </ol>
    </section>
  )
}

function Failures({ revision }: { revision: Revision }) {
  const t = reviewCopy[useLocale().locale]
  const failures = revision.validation.checks.filter((c) => !c.passed)
  if (!failures.length) return null
  return <div><ul className="space-y-1 text-sm text-compromise">{failures.map((c, i) => <li key={i}>{c.detail}</li>)}</ul><p className="mt-3 text-sm text-ink-soft">{t.noFamily}</p></div>
}

function FamilyForm({ draft, revision, family, onEdit }: { draft: Draft; revision: Revision; family: QuestionFamily; onEdit: (key: string, edit: FamilyEdit | null, changed: boolean) => void }) {
  const { locale } = useLocale()
  const t = reviewCopy[locale]
  const id = useId()
  const client = useQueryClient()
  const [initial] = useState(() => formOf(family))
  const [form, setForm] = useState(initial)
  const resample = useMutation({ mutationFn: (seed: number) => api<Preview>(`/drafts/${draft.id}/preview`, { ...editOf(form), seed }) })
  const save = useAction<Draft>()
  const approve = useAction<QuestionFamily>(t.approvedToast)
  const reject = useAction<Draft>(t.rejectedToast)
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
        if (failure) toast.warning(`${t.version} ${latest.version} ${t.fails}: ${failure.detail}`)
        else toast.success(`${t.version} ${latest.version} ${savedChecks[locale]}`)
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
            <Label htmlFor={`${id}-relation`}>{t.relation} <span className="font-normal text-muted-foreground">{t.unknown} {family.unknown}</span></Label>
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
          <thead><tr className="text-xs text-muted-foreground"><th /><th className="px-1 font-normal">min</th><th className="px-1 font-normal">max</th><th className="px-1 font-normal">{t.step}</th></tr></thead>
          <tbody>
            {form.parameters.map((p, i) => (
              <tr key={p.name}>
                <th scope="row" className="pr-2 text-right font-mono font-normal text-ink">{p.name}</th>
                {(['min', 'max', 'step'] as const).map((field) => (
                  <td key={field} className="p-1">
                    <Input type="number" inputMode="numeric" min={field === 'step' ? 1 : 0} aria-label={`${p.name} ${field}`} aria-invalid={!whole(p[field])} value={p[field]} readOnly={!open}
                      className="h-10 w-20 font-mono" onChange={(e) => update({ parameters: form.parameters.map((x, j) => (j === i ? { ...x, [field]: e.target.value } : x)) })} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <details className="border-t pt-3">
        <summary className="cursor-pointer font-medium text-ink">{t.quantities}</summary>
        <div className="mt-3 space-y-4">
          {form.quantities?.map((quantity, i) => (
            <fieldset key={quantity.name} className="grid gap-2 border-l-2 pl-3 sm:grid-cols-2">
              <legend className="font-mono text-xs text-ink"><Meta>{quantity.name}{family.quantities[i].role}</Meta></legend>
              <div className="grid gap-2"><Label htmlFor={`${id}-quantity-${i}-ms`}>Bahasa Melayu</Label><Input id={`${id}-quantity-${i}-ms`} value={quantity.label_ms} maxLength={80} readOnly={!open} onChange={(e) => update({ quantities: form.quantities!.map((q, j) => j === i ? { ...q, label_ms: e.target.value } : q) })} /></div>
              <div className="grid gap-2"><Label htmlFor={`${id}-quantity-${i}-en`}>English</Label><Input id={`${id}-quantity-${i}-en`} value={quantity.label_en} maxLength={80} readOnly={!open} onChange={(e) => update({ quantities: form.quantities!.map((q, j) => j === i ? { ...q, label_en: e.target.value } : q) })} /></div>
              <div className="grid gap-2 sm:col-span-2"><Label htmlFor={`${id}-quantity-${i}-unit`}>{t.unit}</Label><Input id={`${id}-quantity-${i}-unit`} aria-label={`${quantity.name} ${t.unit}`} value={quantity.unit ?? ''} readOnly={!open} placeholder={t.noUnit} className="max-w-36 font-mono" onChange={(e) => update({ quantities: form.quantities!.map((q, j) => j === i ? { ...q, unit: e.target.value || null } : q) })} /></div>
            </fieldset>
          ))}
        </div>
      </details>
      {form.distractors && <details className="border-t pt-3">
        <summary className="cursor-pointer font-medium text-ink">{t.distractors}</summary>
        <div className="mt-3 space-y-4">{form.distractors.map((distractor, i) => (
          <fieldset key={i} className="grid gap-2 border-l-2 pl-3 sm:grid-cols-2">
            <legend className="text-xs font-medium text-ink">{t.distractor} {i + 1}</legend>
            <div className="grid gap-2 sm:col-span-2"><Label htmlFor={`${id}-distractor-${i}`}>{t.expression}</Label><Input id={`${id}-distractor-${i}`} value={distractor.expression} maxLength={120} readOnly={!open} className="font-mono" onChange={(e) => update({ distractors: form.distractors!.map((d, j) => j === i ? { ...d, expression: e.target.value } : d) })} /></div>
            {(['ms', 'en'] as const).map((lang) => <div key={lang} className="grid gap-2"><Label htmlFor={`${id}-distractor-${i}-${lang}`}>{t.reason} ({lang === 'ms' ? 'Bahasa Melayu' : 'English'})</Label><Input id={`${id}-distractor-${i}-${lang}`} value={distractor[`rationale_${lang}`]} maxLength={200} readOnly={!open} onChange={(e) => update({ distractors: form.distractors!.map((d, j) => j === i ? { ...d, [`rationale_${lang}`]: e.target.value } : d) })} /></div>)}
          </fieldset>
        ))}</div>
      </details>}
      <div className="flex flex-wrap items-start gap-3">
        <Button variant="outline" disabled={!complete || resample.isPending} onClick={() => resample.mutate(Math.floor(Math.random() * 2 ** 31))}><RefreshCw aria-hidden="true" /> {t.resample}</Button>
        {open && (
          <>
            <Button variant="outline" disabled={!complete || !changed || busy} onClick={saveRevision}><RecordIcon aria-hidden="true" /> {t.save}</Button>
            <Button disabled={draft.status !== 'validated' || changed || !complete || busy} onClick={approveRevision}><Check aria-hidden="true" /> {t.approve}</Button>
            <Button variant="ghost" disabled={busy} onClick={() => reject.mutate({ path: `/drafts/${draft.id}/reject` })}><X aria-hidden="true" /> {t.reject}</Button>
          </>
        )}
        <div className="min-w-48 flex-1"><Failures revision={revision} /></div>
      </div>
      {open && <p className="text-xs text-muted-foreground">{t.checkMeaning}</p>}
      {resample.error && <p role="alert" className="rounded-md bg-compromise-soft px-3 py-2 text-sm text-compromise">{resample.error.message}</p>}
      {resample.data && (
        <div className="space-y-2">
          <p className="font-mono text-xs text-ink-soft"><Meta><span>{resample.data.valid} {t.of} {resample.data.checked} {t.valid}</span><span>{resample.data.distinct_answers} {resample.data.distinct_answers === 1 ? t.answer : t.answers}</span></Meta></p>
          {resample.data.samples.map((item) => <div key={item.id} className="paper-sheet p-3"><Question item={item} showAnswer compact /></div>)}
        </div>
      )}
    </div>
  )
}
