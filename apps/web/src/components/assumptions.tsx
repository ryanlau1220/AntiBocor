import { useT } from '@/lib/i18n'
import type { AssumptionName, Assumptions } from '@/lib/assumptions'

/** One checkbox per operational assumption the plan requires the operator to confirm. */
export function AssumptionChecklist({ required, value, onChange }: { required: AssumptionName[]; value: Assumptions; onChange: (value: Assumptions) => void }) {
  const t = useT().assumptions
  return (
    <fieldset className="space-y-2">
      <legend className="sr-only">{t.legend}</legend>
      {required.map((name) => (
        <label key={name} className="flex items-start gap-2 text-sm">
          <input type="checkbox" checked={value[name]} onChange={(e) => onChange({ ...value, [name]: e.target.checked })} className="mt-1 accent-ink" />
          {t[name]}
        </label>
      ))}
    </fieldset>
  )
}
