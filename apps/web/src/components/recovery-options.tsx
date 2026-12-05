import { ReplacementIcon, ResitIcon } from '@/components/icons'
import { useState } from 'react'
import { toast } from 'sonner'
import { DocumentSheet, Empty, StatusStamp } from '@/components/paper'
import { SampleButton } from '@/components/sample-button'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { api, nf, type Incident, type RecoveryOption, type RecoveryOptions } from '@/lib/api'
import { assumptionLabels } from '@/lib/assumptions'
import { useLocale, useT } from '@/lib/i18n'
import { timingSourceLabel } from '@/lib/recovery'
import { formatMyt } from '@/lib/time'

const titles: Record<RecoveryOption['kind'], string> = { reserve: 'Reserve', replacement: 'Fresh compilation', reschedule: 'Reschedule' }

function hours(value: string) {
  return value.trim() === '' ? null : Number(value)
}

function when(timing: RecoveryOption['timings'][number]) {
  if (timing.at) return formatMyt(timing.at)
  if (timing.hours !== null) return `${nf.format(timing.hours)} h`
  return <Empty />
}

/** REC-02: reserve, fresh compilation and reschedule side by side for one not-yet-sat incident. Nothing is saved or applied. */
export function RecoveryComparison({ incident }: { incident: Incident }) {
  const t = useT()
  const ms = useLocale().locale === 'ms'
  const labels: Record<RecoveryOption['kind'], string> = ms ? { reserve: 'Simpanan', replacement: 'Susunan baharu', reschedule: 'Jadual semula' } : titles
  const [reserveLead, setReserveLead] = useState('')
  const [replacementLead, setReplacementLead] = useState('')
  const [result, setResult] = useState<RecoveryOptions | null>(null)
  const [busy, setBusy] = useState(false)
  async function compare() {
    setBusy(true)
    try {
      setResult(await api<RecoveryOptions>(`/incidents/${incident.id}/options`, { reserve_lead_hours: hours(reserveLead), replacement_lead_hours: hours(replacementLead) }))
    } catch (error) {
      toast.error(error instanceof Error ? error.message : String(error))
    } finally {
      setBusy(false)
    }
  }
  const input = (label: string, value: string, onChange: (value: string) => void) => (
    <label className="grid gap-2 text-sm">
      {label}
      <Input type="number" min={0} max={720} step="any" className="w-40" value={value} onChange={(e) => { onChange(e.target.value); setResult(null) }} />
      <span className="text-xs text-muted-foreground">{ms ? 'dimasukkan pengguna' : 'user-entered'}</span>
    </label>
  )
  return (
    <DocumentSheet title={ms ? 'Bandingkan pilihan pemulihan' : 'Compare recovery options'} folio={result?.recommendation ? `${ms ? 'Disyorkan' : 'Recommended'}: ${labels[result.recommendation]}` : undefined}>
      <div className="space-y-4 px-5 pb-5">
        <div className="flex flex-wrap items-end gap-4">
          {input(ms ? 'Tempoh penghantaran simpanan (jam)' : 'Reserve delivery lead time (hours)', reserveLead, setReserveLead)}
          {input(ms ? 'Tempoh pencetakan dan penghantaran (jam)' : 'Printing and delivery lead time (hours)', replacementLead, setReplacementLead)}
          <div className="flex items-center gap-4 pb-6"><SampleButton label={t.sample.leadTimes} icon={ResitIcon} onClick={() => { setReserveLead('6'); setReplacementLead('48'); setResult(null) }} />
          <Button variant="outline" disabled={busy} onClick={() => void compare()}><ReplacementIcon aria-hidden="true" /> {ms ? 'Bandingkan pilihan' : 'Compare options'}</Button></div>
        </div>
        {result && <>
          <p className="text-sm text-ink-soft">{result.recommendation_reason}</p>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <caption className="sr-only">{ms ? 'Pilihan pemulihan' : 'Recovery options'}</caption>
              <thead>
                <tr className="text-left align-bottom">
                  <th className="w-36 pb-2"><span className="sr-only">{ms ? 'Aspek' : 'Aspect'}</span></th>
                  {result.options.map((o) => (
                    <th key={o.kind} scope="col" className="pb-2 pr-3 font-display text-base font-medium text-ink">
                      {labels[o.kind]}{o.recommended && <StatusStamp tone="verified" className="ml-2">{ms ? 'Disyorkan' : 'Recommended'}</StatusStamp>}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="align-top">
                <tr className="border-t">
                  <th scope="row" className="py-2 text-left text-xs font-normal text-muted-foreground">{ms ? 'Ketersediaan' : 'Availability'}</th>
                  {result.options.map((o) => <td key={o.kind} className="py-2 pr-3">{o.available ? <span className="text-verified">{ms ? 'Tersedia' : 'Available'}</span> : <span className="text-compromise">{o.disabled_reason}</span>}</td>)}
                </tr>
                <tr className="border-t">
                  <th scope="row" className="py-2 text-left text-xs font-normal text-muted-foreground">{ms ? 'Semakan pengendali' : 'Operator checks'}</th>
                  {result.options.map((o) => <td key={o.kind} className="py-2 pr-3"><ul className="space-y-1 text-xs text-ink-soft">{o.required_assumptions.map((name) => <li key={name}>{assumptionLabels[name]}</li>)}</ul></td>)}
                </tr>
                <tr className="border-t">
                  <th scope="row" className="py-2 text-left text-xs font-normal text-muted-foreground">{ms ? 'Masa' : 'Timings'}</th>
                  {result.options.map((o) => (
                    <td key={o.kind} className="py-2 pr-3">
                      <ul className="space-y-1 text-xs">{o.timings.map((t) => <li key={t.label}><span className="text-ink">{t.label}: {when(t)}</span> {t.source !== 'recorded' && <span className="text-muted-foreground">({timingSourceLabel(t.source)})</span>}</li>)}</ul>
                    </td>
                  ))}
                </tr>
                <tr className="border-t">
                  <th scope="row" className="py-2 text-left text-xs font-normal text-muted-foreground">{ms ? 'Kesan pendedahan' : 'Exposure impact'}</th>
                  {result.options.map((o) => (
                    <td key={o.kind} className="py-2 pr-3">
                      <ul className="space-y-1 text-xs text-ink-soft">
                        <li>{nf.format(o.exposure.candidates_switched)} {ms ? 'calon menduduki kertas lain' : 'candidates sit a different paper'}</li>
                        <li>{nf.format(o.exposure.candidates_delayed)} {ms ? 'calon menduduki kemudian' : 'candidates sit later'}</li>
                        <li className="text-uncertain">+{nf.format(o.exposure.uncertain_related_candidates)} {ms ? 'berkaitan belum pasti, tidak dikira' : 'uncertain related, not counted'}</li>
                        {o.kind === 'reserve' && o.exposure.reserves_with_uncertain_overlap > 0 && <li className="text-uncertain">{o.exposure.reserves_with_uncertain_overlap} {ms ? 'kertas simpanan dengan pertindihan belum pasti' : 'reserve(s) with uncertain overlap'}</li>}
                        <li>{o.exposure.excluded_family_count} {ms ? 'keluarga dikecualikan' : 'families excluded'}</li>
                        {o.kind === 'reserve' && <li>{o.eligible_reserve_ids.length} {ms ? 'kertas simpanan layak' : 'eligible reserve(s)'}</li>}
                      </ul>
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </>}
      </div>
    </DocumentSheet>
  )
}
