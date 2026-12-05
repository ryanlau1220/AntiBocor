import { useState } from 'react'
import { Spinner } from '@/components/ui/spinner'
import { Meta } from '@/components/paper'
import { useMutation } from '@tanstack/react-query'
import type { Blueprint, BlueprintCheck, BlueprintContent, BlueprintSlot } from '@/client'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { api, useAction, type Scenario } from '@/lib/api'
import { NativeSelect } from '@/components/ui/native-select'

const field = 'w-full'

/** Edits an unissued blueprint version; issued compilation snapshots never change. */
export function BlueprintEditor({ scenario }: { scenario: Scenario }) {
  const { version, ...original } = scenario.blueprint
  const [draft, setDraft] = useState<BlueprintContent>(original)
  const [open, setOpen] = useState(false)
  const save = useAction<Blueprint>('Blueprint saved')
  const check = useMutation({ mutationFn: (content: BlueprintContent) => api<BlueprintCheck>(`/scenarios/${scenario.scenario.id}/blueprint/check`, content) })
  const sections = draft.sections
  const total = sections.reduce((sum, section) => sum + section.slots.reduce((n, slot) => n + slot.marks * (slot.count ?? 1), 0), 0)
  const content = { ...draft, total_marks: total }
  function editSection(index: number, change: Partial<BlueprintContent['sections'][number]>) {
    setDraft({ ...draft, sections: sections.map((section, i) => i === index ? { ...section, ...change } : section) })
    check.reset()
  }
  function editSlot(sectionIndex: number, slotIndex: number, change: Partial<BlueprintSlot>) {
    const section = sections[sectionIndex]
    editSection(sectionIndex, { slots: section.slots.map((slot, i) => i === slotIndex ? { ...slot, ...change } : slot) })
  }
  function malaysiaInput(value: string) {
    if (!value) return ''
    const parts = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Kuala_Lumpur', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(new Date(value))
    return parts.replace(' ', 'T')
  }
  async function saveDraft() {
    try {
      await save.mutateAsync({ path: `/scenarios/${scenario.scenario.id}/blueprint`, body: content })
      setOpen(false)
    } catch { /* The action displays the server error. */ }
  }
  return <div className="border-t pt-3">
    <Button type="button" variant="outline" className="w-full" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Close blueprint editor' : 'Edit blueprint'}</Button>
    {open && <div className="mt-4 space-y-4">
      <div className="grid gap-2">
        <Label htmlFor="blueprint-subject">Subject</Label>
        <Input id="blueprint-subject" value={draft.subject ?? ''} maxLength={80} onChange={(e) => { setDraft({ ...draft, subject: e.target.value }); check.reset() }} />
        <Label htmlFor="blueprint-title-en">Title (English)</Label>
        <Input id="blueprint-title-en" value={draft.title.en} onChange={(e) => { setDraft({ ...draft, title: { ...draft.title, en: e.target.value } }); check.reset() }} />
        <Label htmlFor="blueprint-title-ms">Title (Bahasa Melayu)</Label>
        <Input id="blueprint-title-ms" value={draft.title.ms} onChange={(e) => { setDraft({ ...draft, title: { ...draft.title, ms: e.target.value } }); check.reset() }} />
        <Label htmlFor="blueprint-code">Paper code</Label>
        <Input id="blueprint-code" value={draft.sitting.paper_code} maxLength={40} onChange={(e) => { setDraft({ ...draft, sitting: { ...draft.sitting, paper_code: e.target.value } }); check.reset() }} />
        {([['starts_at', 'Sitting start (Malaysia time)'], ['ends_at', 'Sitting end (Malaysia time)']] as const).map(([key, label]) => <div key={key} className="grid gap-1.5"><Label htmlFor={`blueprint-${key}`}>{label}</Label><Input id={`blueprint-${key}`} type="datetime-local" value={malaysiaInput(draft.sitting[key])} onChange={(e) => { if (e.target.value) setDraft({ ...draft, sitting: { ...draft.sitting, [key]: `${e.target.value}:00+08:00` } }); check.reset() }} /></div>)}
      </div>
      {sections.map((section, si) => <fieldset key={si} className="space-y-3 border-t pt-3">
        <legend className="px-1 font-display text-lg">Section {si + 1}</legend>
        <div className="grid gap-2">
          <Label htmlFor={`section-id-${si}`}>Section ID</Label><Input id={`section-id-${si}`} value={section.id} onChange={(e) => editSection(si, { id: e.target.value })} />
          <Label htmlFor={`section-en-${si}`}>Title (English)</Label><Input id={`section-en-${si}`} value={section.title.en} onChange={(e) => editSection(si, { title: { ...section.title, en: e.target.value } })} />
          <Label htmlFor={`section-ms-${si}`}>Title (Bahasa Melayu)</Label><Input id={`section-ms-${si}`} value={section.title.ms} onChange={(e) => editSection(si, { title: { ...section.title, ms: e.target.value } })} />
        </div>
        {section.slots.map((slot, qi) => <div key={qi} className="space-y-2 border-l-2 border-rule pl-3">
          <Label htmlFor={`slot-objective-${si}-${qi}`}>Objective {qi + 1}</Label>
          <NativeSelect id={`slot-objective-${si}-${qi}`} className={field} value={slot.objective_id} onChange={(e) => editSlot(si, qi, { objective_id: e.target.value })}>{scenario.objectives.map((o) => <option key={o.id} value={o.id}>{o.title.en}</option>)}</NativeSelect>
          <div className="grid grid-cols-2 gap-2">
            <div><Label htmlFor={`slot-count-${si}-${qi}`}>Questions</Label><Input id={`slot-count-${si}-${qi}`} type="number" min={1} max={20} value={slot.count ?? 1} onChange={(e) => editSlot(si, qi, { count: Number(e.target.value) })} /></div>
            <div><Label htmlFor={`slot-marks-${si}-${qi}`}>Marks each</Label><Input id={`slot-marks-${si}-${qi}`} type="number" min={1} max={20} value={slot.marks} onChange={(e) => editSlot(si, qi, { marks: Number(e.target.value) })} /></div>
          </div>
          <Label htmlFor={`slot-kind-${si}-${qi}`}>Question type</Label><NativeSelect id={`slot-kind-${si}-${qi}`} className={field} value={slot.kind ?? ''} onChange={(e) => editSlot(si, qi, { kind: (e.target.value || null) as BlueprintSlot['kind'] })}><option value="">Any</option><option value="numeric">Numeric</option><option value="multiple_choice">Multiple choice</option><option value="structured">Structured</option></NativeSelect>
          <Label htmlFor={`slot-level-${si}-${qi}`}>Cognitive level</Label><NativeSelect id={`slot-level-${si}-${qi}`} className={field} value={slot.cognitive_level ?? ''} onChange={(e) => editSlot(si, qi, { cognitive_level: (e.target.value || null) as BlueprintSlot['cognitive_level'] })}><option value="">Any</option><option value="knowledge">Knowledge</option><option value="application">Application</option><option value="reasoning">Reasoning</option></NativeSelect>
          {section.slots.length > 1 && <Button type="button" size="sm" variant="ghost" onClick={() => editSection(si, { slots: section.slots.filter((_, i) => i !== qi) })}>Remove objective</Button>}
        </div>)}
        <div className="flex flex-wrap gap-2"><Button type="button" size="sm" variant="outline" disabled={section.slots.length >= 20} onClick={() => editSection(si, { slots: [...section.slots, { objective_id: scenario.objectives[0].id, marks: 3, count: 1, kind: null, cognitive_level: null }] })}>Add objective</Button>{sections.length > 1 && <Button type="button" size="sm" variant="ghost" onClick={() => { setDraft({ ...draft, sections: sections.filter((_, i) => i !== si) }); check.reset() }}>Remove section</Button>}</div>
      </fieldset>)}
      <Button type="button" size="sm" variant="outline" disabled={sections.length >= 10} onClick={() => { setDraft({ ...draft, sections: [...sections, { id: `section-${sections.length + 1}`, title: { en: `Section ${sections.length + 1}`, ms: `Bahagian ${sections.length + 1}` }, slots: [{ objective_id: scenario.objectives[0].id, marks: 3, count: 1, kind: null, cognitive_level: null }] }] }); check.reset() }}>Add section</Button>
      <p className="font-mono text-xs"><Meta><span>{total} marks</span><span>{sections.reduce((n, section) => n + section.slots.reduce((s, slot) => s + (slot.count ?? 1), 0), 0)} questions</span></Meta></p>
      <div className="flex flex-wrap gap-2"><Button type="button" variant="outline" disabled={check.isPending} onClick={() => check.mutate(content)}>{check.isPending && <Spinner />}{check.isPending ? 'Checking' : 'Check feasibility'}</Button><Button type="button" disabled={save.isPending} onClick={() => void saveDraft()}>{save.isPending && <Spinner />}{save.isPending ? 'Saving' : 'Save blueprint'}</Button></div>
      {check.isError && <p role="alert" className="text-xs text-compromise">{check.error.message}</p>}
      {check.data && <div role="status" className="text-xs">{check.data.feasible ? 'Inventory can fill this blueprint.' : check.data.issues.map((issue, i) => <p key={i} className="text-compromise">{issue.message}</p>)}</div>}
      {save.isError && <p role="alert" className="text-xs text-compromise">{save.error.message}</p>}
    </div>}
  </div>
}
