import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  scenarioApiScenarioGet, type Approval, type Attempt, type Batch, type Check, type Compilation, type Draft, type ExamForm, type Objective, type Preview, type PreviewRequest,
  type QuestionFamily, type QuestionInstance, type RetrievedChunk, type Revision, type RevisionRequest, type ScenarioResponse, type SourceSummary, type StorageSite, type Validation,
  type ConfirmedScope, type ScopeItemOutput, type Channels, type InstanceCandidate, type PaperCandidate, type Fusion, type OcrLine, type OcrPass, type Report,
  type IncludableItem, type Related, type Impact, type Decision, type Included, type Incident, type Shortage, type Plan, type Deployment,
  type AssignmentPreview, type QuestionChange, type RecoveryOptions, type RecoveryOption, type CumulativeExposure,
} from '@/client'

export type { Approval, Attempt, Batch, Check, Compilation, Draft, ExamForm, Objective, Preview, PreviewRequest, QuestionFamily, QuestionInstance, RetrievedChunk, Revision, RevisionRequest, SourceSummary, StorageSite, Validation,
  Channels, InstanceCandidate, PaperCandidate, Fusion, OcrLine, OcrPass, Report, IncludableItem, Related, Impact, Decision, Included, Incident, Shortage, Plan, Deployment,
  AssignmentPreview, QuestionChange, RecoveryOptions, RecoveryOption, CumulativeExposure }
/** The editable part of a family; OpenAPI inlines it into RevisionRequest and PreviewRequest. */
export type FamilyEdit = Omit<RevisionRequest, 'version'>

export type Scope = ConfirmedScope['type']
export type ScopeItem = ScopeItemOutput
export type Scenario = ScenarioResponse
export const reasonText: Record<Related['reason'], string> = {
  same_evidence: 'Also in this evidence', same_family: 'Same family, other numbers', same_structure: 'Same arithmetic structure, different wording', same_storage_site: 'Same storage site',
}

export class ApiError extends Error {
  constructor(message: string, readonly detail: unknown) {
    super(message)
  }
}

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const multipart = body instanceof FormData
  const init = body === undefined ? undefined : { method: 'POST', headers: multipart ? undefined : { 'Content-Type': 'application/json' }, body: multipart ? body : JSON.stringify(body) }
  const response = await fetch(`/api${path}`, init)
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    const detail = data.detail
    const message = typeof detail === 'string' ? detail : detail?.message ?? `Request failed (${response.status})`
    throw new ApiError(message, detail)
  }
  return response.json() as Promise<T>
}

export function useScenario() {
  return useQuery({
    queryKey: ['scenario'],
    queryFn: async () => {
      const { data } = await scenarioApiScenarioGet({ throwOnError: true, baseUrl: window.location.origin })
      return data
    },
    retry: 1,
  })
}

export function useAction<T = unknown>(success?: string | ((result: T) => string | undefined)) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) => api<T>(path, body ?? {}),
    onSuccess: (result) => {
      const message = typeof success === 'function' ? success(result) : success
      if (message) toast.success(message)
      void client.invalidateQueries({ queryKey: ['scenario'] })
    },
    onError: (error) => toast.error(error.message),
  })
}

export const nf = new Intl.NumberFormat('en-MY')

export function siteOf(scenario: Scenario, id: string) {
  return scenario.network.storage_sites.find((site) => site.id === id)
}

export function batchOf(scenario: Scenario, id: string | null | undefined) {
  return scenario.network.batches.find((batch) => batch.id === id)
}

export function candidates(batch: Batch) {
  return batch.centres.reduce((sum, centre) => sum + centre.candidate_count, 0)
}

export function totalCandidates(scenario: Scenario) {
  return scenario.network.batches.reduce((sum, batch) => sum + candidates(batch), 0)
}

export function objectiveTitle(scenario: Scenario, id: string) {
  return scenario.objectives.find((objective) => objective.id === id)?.title.en ?? id
}

export function shortId(id: string) {
  return id.replace(/^comp-[a-f0-9]+-/, '').replace(/^item-/, '').replace(/^incident-/, '#')
}

/** Human name for a paper: "Perak paper", "Shared paper", "Reserve 2", "Selangor replacement". */
export function paperName(scenario: Scenario, formId: string) {
  const reserve = formId.match(/^comp-[a-f0-9]+-reserve-(\d+)$/)
  if (reserve) return `Reserve ${reserve[1]}`
  if (scenario.compilation?.mode === 'shared' && formId.startsWith(scenario.compilation.id)) return 'Shared paper'
  const batch = scenario.network.batches.find((b) => formId.endsWith(`-${b.id}`))
  const replacement = scenario.state?.replacement_ids.some((id) => formId.startsWith(id)) || (scenario.compilation && !formId.startsWith(scenario.compilation.id))
  return `${batch?.name ?? 'Unknown'} ${replacement ? 'replacement' : 'paper'}`
}

export function latestFamilies(scenario: Scenario) {
  const latest = new Map<string, QuestionFamily>()
  for (const family of scenario.families) {
    const known = latest.get(family.family_id)
    if (!known || (family.version ?? 1) > (known.version ?? 1)) latest.set(family.family_id, family)
  }
  return [...latest.values()]
}

export function timeAgo(iso: string) {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000)
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  return hours < 24 ? `${hours} h ago` : new Date(iso).toLocaleDateString('en-MY', { day: 'numeric', month: 'short', timeZone: 'Asia/Kuala_Lumpur' })
}

export function scopeLabel(incident: Pick<Incident, 'scope'>, scenario?: Scenario) {
  if (!incident.scope) return 'Unconfirmed'
  const { type, id } = incident.scope
  if (scenario && type === 'storage_site') return siteOf(scenario, id)?.name ?? id
  if (scenario && type === 'batch') return `${batchOf(scenario, id)?.name ?? id} paper`
  if (scenario && type === 'paper') return paperName(scenario, id)
  const kind = { instance: 'Question', family: 'Question family', batch: 'Batch', paper: 'Paper', storage_site: 'Storage site' }[type]
  return `${kind} ${shortId(id)}`
}

/** "Question 2 on the Selangor paper" or "Question 1 on Reserve 2", from the papers in use. */
export function questionLabel(scenario: Scenario, instanceId: string) {
  for (const form of [...(scenario.active?.forms ?? []), ...(scenario.compilation?.forms ?? [])]) {
    const n = form.instances.findIndex((item) => item.id === instanceId)
    if (n < 0) continue
    const name = paperName(scenario, form.id)
    return `Question ${n + 1} on ${name.startsWith('Reserve') ? name : `the ${name}`}`
  }
  return `Question ${shortId(instanceId)}`
}
