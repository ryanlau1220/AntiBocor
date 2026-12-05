import { useMutation, useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { PenLine } from 'lucide-react'
import { useState } from 'react'
import type { InventoryPlan, PolicyVariant } from '@/client'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { api, nf, objectiveTitle, type Scenario } from '@/lib/api'
import { authoringSearch, inventorySnapshotKey, proofText } from '@/lib/plan'
import { cn } from '@/lib/utils'
import { useLocale } from '@/lib/i18n'

type Body = { variants: PolicyVariant[]; prove: boolean }

/** CMP-R3: families each objective needs under the stored policy and any policy the examiner chooses to compare, against the approved inventory. Nothing is saved or applied. */
export function InventoryPlanPanel({ scenario }: { scenario: Scenario }) {
  const { locale } = useLocale()
  const tr = (en: string, ms: string) => locale === 'ms' ? ms : en
  const [variants, setVariants] = useState<PolicyVariant[]>([])
  const [draft, setDraft] = useState({ max_shared_families: 1, max_shared_instances: 0, reserve_count: scenario.blueprint.reserve_count })
  const [proof, setProof] = useState<{ key: string; result: InventoryPlan } | null>(null)
  const key = inventorySnapshotKey(scenario, variants)
  const plan = useQuery({ queryKey: ['inventory-plan', key], queryFn: () => api<InventoryPlan>('/inventory-plan', { variants, prove: false } satisfies Body), retry: false })
  const prove = useMutation({ mutationFn: async () => ({ key, result: await api<InventoryPlan>('/inventory-plan', { variants, prove: true } satisfies Body) }), onSuccess: setProof })
  // A solver run belongs to the variants it was made for; any change discards it.
  const shown = proof?.key === key ? proof.result : plan.data
  return (
    <div className="rounded-lg border bg-card p-5" aria-busy={plan.isPending}>
      <p className="eyebrow mb-3">{tr('Inventory plan', 'Pelan inventori')}</p>
      {plan.isError && <p role="alert" className="text-xs text-compromise">{plan.error.message}</p>}
      {shown?.variants.map((variant, index) => (
        <section key={index} className="mb-4 border-b pb-3 last:mb-0 last:border-0 last:pb-0" aria-label={index === 0 ? tr('Stored policy', 'Dasar tersimpan') : `${tr('Compared policy', 'Dasar perbandingan')} ${index}`}>
          <p className="text-xs font-semibold text-ink">
            {index === 0 ? tr('Stored policy', 'Dasar tersimpan') : `${tr('Compared policy', 'Dasar perbandingan')} ${index}`} · {variant.papers} {tr('papers', 'kertas')} · {variant.policy.max_shared_families} {tr('shared families', 'keluarga dikongsi')} · {variant.policy.reserve_count} {tr('reserves', 'simpanan')}
            {index > 0 && <button type="button" className="ml-2 font-normal underline" onClick={() => { setVariants(variants.filter((_, n) => n !== index - 1)); setProof(null) }}>{tr('Remove', 'Buang')}</button>}
          </p>
          <table className="mt-2 w-full text-xs">
            <caption className="sr-only">{tr('Independent families per objective', 'Keluarga bebas mengikut objektif')}</caption>
            <thead><tr className="text-left text-[10px] text-muted-foreground"><th className="py-1 font-normal">{tr('Objective', 'Objektif')}</th><th className="py-1 text-right font-normal">{tr('Marks', 'Markah')}</th><th className="py-1 text-right font-normal" title={tr('Necessary lower bound', 'Had minimum yang diperlukan')}>{tr('Need ≥', 'Perlu ≥')}</th><th className="py-1 text-right font-normal">{tr('Usable', 'Boleh guna')}</th><th className="py-1 text-right font-normal">{tr('Missing', 'Kurang')}</th><th className="py-1"><span className="sr-only">{tr('Action', 'Tindakan')}</span></th></tr></thead>
            <tbody>
              {variant.objectives.map((row) => (
                <tr key={`${row.objective_id}-${row.marks}`} className="border-t">
                  <td className="py-1 pr-2">{objectiveTitle(scenario, row.objective_id)}{row.kinds.length > 0 && <span className="text-muted-foreground"> · {row.kinds.join(', ').replace('_', ' ')}</span>}</td>
                  <td className="py-1 text-right font-mono">{row.marks}</td>
                  <td className="py-1 text-right font-mono">{row.required}</td>
                  <td className={cn('py-1 text-right font-mono', row.missing > 0 && 'text-compromise')}>{row.usable}</td>
                  <td className={cn('py-1 text-right font-mono', row.missing > 0 && 'font-semibold text-compromise')}>{row.missing}</td>
                  <td className="py-1 text-right">
                    {row.missing > 0 && !row.kinds.includes('structured') && (
                      <Button asChild size="sm" variant="outline"><Link to="/studio" search={authoringSearch(row)}><PenLine aria-hidden="true" /> {tr('Author', 'Gubal')} {row.missing}</Link></Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className={cn('mt-2 text-xs', variant.lower_bound_met ? 'text-verified' : 'text-compromise')} role="status">
            {variant.lower_bound_met ? tr('Lower bound met; this does not prove the papers compile.', 'Had minimum dipenuhi; ini tidak membuktikan kertas boleh disusun.') : tr(`At least ${variant.total_missing} more families needed.`, `Sekurang-kurangnya ${variant.total_missing} lagi keluarga diperlukan.`)}
            {variant.objectives.some((row) => row.kind_or_matching_short) && tr(' Some slots still cannot be filled by distinct families.', ' Beberapa slot masih tidak dapat diisi dengan keluarga berbeza.')}
          </p>
          <p className="text-[11px] text-muted-foreground">
            {proofText(variant.solver, locale)}
          </p>
          {variant.candidates_may_share_questions && <p className="text-[11px] text-compromise">{tr(`This policy permits sharing, so the ${nf.format(variant.candidates)} candidates are not isolated from one another.`, `Dasar ini membenarkan perkongsian, jadi ${nf.format(variant.candidates)} calon tidak diasingkan antara satu sama lain.`)}</p>}
        </section>
      ))}
      <form className="mt-3 grid grid-cols-3 gap-2 border-t pt-3" onSubmit={(e) => { e.preventDefault(); if (variants.length < 4) { setVariants([...variants, { mode: 'isolated', ...draft }]); setProof(null) } }}>
        {([['max_shared_families', tr('Shared families', 'Keluarga dikongsi')], ['max_shared_instances', tr('Shared questions', 'Soalan dikongsi')], ['reserve_count', tr('Reserves', 'Simpanan')]] as const).map(([field, label]) => (
          <div key={field} className="grid gap-1"><Label htmlFor={`plan-${field}`} className="text-[11px]">{label}</Label>
            <Input id={`plan-${field}`} type="number" min={0} max={field === 'reserve_count' ? 10 : 20} value={draft[field]} onChange={(e) => setDraft({ ...draft, [field]: Number(e.target.value) })} /></div>
        ))}
        <Button type="submit" size="sm" variant="outline" className="col-span-3" disabled={variants.length >= 4}>{tr('Compare this policy', 'Bandingkan dasar ini')}</Button>
      </form>
      <Button type="button" size="sm" variant="outline" className="mt-2 w-full" disabled={prove.isPending} onClick={() => prove.mutate()}>{prove.isPending ? tr('Solving…', 'Menyelesaikan…') : tr('Run solver check', 'Jalankan semakan penyelesai')}</Button>
      {prove.isError && <p role="alert" className="mt-1 text-xs text-compromise">{prove.error.message}</p>}
    </div>
  )
}
