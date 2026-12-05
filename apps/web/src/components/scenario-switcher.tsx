import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy } from 'lucide-react'
import { toast } from 'sonner'
import type { PresetSummary, ScenarioSummary } from '@/client'
import { Button } from '@/components/ui/button'
import { api, useScenario } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { useUnsavedEvidence } from '@/lib/unsaved-evidence'

const selectClass = 'h-8 max-w-48 rounded-md border border-control bg-sheet px-2 text-sm text-ink disabled:opacity-50'

/** Switch, create and duplicate scenarios; every action makes the resulting scenario active. */
export function ScenarioSwitcher() {
  const current = useScenario().data?.scenario
  return current ? <Switcher current={current} /> : null
}
function Switcher({ current }: { current: ScenarioSummary }) {
  const t = useT()
  const unsavedEvidence = useUnsavedEvidence()
  const client = useQueryClient()
  const scenarios = useQuery({ queryKey: ['scenarios'], queryFn: () => api<ScenarioSummary[]>('/scenarios') })
  const presets = useQuery({ queryKey: ['presets'], queryFn: () => api<PresetSummary[]>('/presets'), staleTime: Infinity })
  const action = useMutation({
    mutationFn: async (step: () => Promise<Pick<ScenarioSummary, 'id'>>) => {
      const target = await step()
      return api<ScenarioSummary>(`/scenarios/${target.id}/activate`, {})
    },
    onSuccess: (scenario) => {
      toast.success(t.scenario.active(scenario.name))
      void client.invalidateQueries()
    },
    onError: (error) => toast.error(error.message),
  })
  const presetOf = (id: string) => presets.data?.find((preset) => preset.id === id)
  return (
    <div className="flex flex-wrap items-center gap-2">
      <select aria-label={t.scenario.switch} title={unsavedEvidence ? t.evidenceUx.finishFirst : undefined} className={selectClass} value={current.id} disabled={action.isPending || unsavedEvidence}
        onChange={(event) => { const id = event.target.value; action.mutate(async () => ({ id })) }}>
        {(scenarios.data ?? [current]).map((scenario) => <option key={scenario.id} value={scenario.id}>{scenario.name}</option>)}
      </select>
      <select aria-label={t.scenario.create} title={unsavedEvidence ? t.evidenceUx.finishFirst : undefined} className={selectClass} value="" disabled={action.isPending || !presets.data || unsavedEvidence}
        onChange={(event) => {
          const preset = presetOf(event.target.value)
          if (preset) action.mutate(() => api<ScenarioSummary>('/scenarios', { name: preset.name, preset: preset.id }))
        }}>
        <option value="" disabled>{t.scenario.create}</option>
        {presets.data?.map((preset) => <option key={preset.id} value={preset.id} title={preset.description}>{preset.name}</option>)}
      </select>
      <Button variant="outline" size="sm" title={unsavedEvidence ? t.evidenceUx.finishFirst : undefined} disabled={action.isPending || unsavedEvidence}
        onClick={() => action.mutate(() => api<ScenarioSummary>(`/scenarios/${current.id}/duplicate`, { name: `${current.name.slice(0, 75)} copy` }))}>
        <Copy aria-hidden="true" />{t.scenario.duplicate}
      </Button>
    </div>
  )
}
