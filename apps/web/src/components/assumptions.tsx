import { assumptionLabels, type AssumptionName, type Assumptions } from '@/lib/assumptions'

/** One checkbox per operational assumption the plan requires the operator to confirm. */
export function AssumptionChecklist({ required, value, onChange }: { required: AssumptionName[]; value: Assumptions; onChange: (value: Assumptions) => void }) {
  return (
    <fieldset className="space-y-2">
      <legend className="sr-only">Operational assumptions</legend>
      {required.map((name) => (
        <label key={name} className="flex items-start gap-2 text-sm">
          <input type="checkbox" checked={value[name]} onChange={(e) => onChange({ ...value, [name]: e.target.checked })} className="mt-1 accent-intaglio" />
          {assumptionLabels[name]}
        </label>
      ))}
    </fieldset>
  )
}
