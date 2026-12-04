import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  scenarioApiScenarioGet, type Approval, type Attempt, type Batch, type Check, type Compilation, type Draft, type ExamForm, type Objective, type Preview, type PreviewRequest,
  type QuestionFamily, type QuestionInstance, type RetrievedChunk, type Revision, type RevisionRequest, type ScenarioResponse, type SourceSummary, type StorageSite, type Validation,
} from '@/client'

export type { Approval, Attempt, Batch, Check, Compilation, Draft, ExamForm, Objective, Preview, PreviewRequest, QuestionFamily, QuestionInstance, RetrievedChunk, Revision, RevisionRequest, SourceSummary, StorageSite, Validation }
/** The editable part of a family; OpenAPI inlines it into RevisionRequest and PreviewRequest. */
export type FamilyEdit = Omit<RevisionRequest, 'version'>

export type Scope = 'instance' | 'family' | 'batch' | 'paper' | 'storage_site'
export type ScopeItem = { type: 'instance' | 'family' | 'batch' | 'paper'; id: string }
export type Channels = {
  code: boolean; wording: number; coverage: number; numbers: { expected: number; found: number }
  equation: 'exact' | 'operators_differ' | null; semantic_rank: number | null; semantic_cosine: number | null
}
export type InstanceCandidate = {
  instance_id: string; family_id: string; form_ids: string[]; batch_ids: string[]; storage_site_ids: string[]; question_numbers: Record<string, number>
  language: 'ms' | 'en'; stem: string; level: 'instance' | 'family' | 'none'; agreeing: ('code' | 'wording' | 'numbers' | 'equation' | 'semantic')[]; channels: Channels; spans: number[]; contradictions: string[]
}
export type PaperCandidate = { form_id: string; batch_id: string | null; storage_site_id: string; is_reserve: boolean; code: boolean; questions: string[]; families: string[] }
export type Fusion = {
  lead: ScopeItem | null; lead_reason: string | null; other_leads: ScopeItem[]; shown: ScopeItem[]; abstention_reason: string | null; contradictions: string[]; score_note: string
  instances: InstanceCandidate[]; families: InstanceCandidate[]; papers: PaperCandidate[]
  storage_sites: { storage_site_id: string; form_ids: string[]; questions: number; families: number; code: boolean }[]
}
export type OcrLine = { text: string; score: number | null; box: [number, number, number, number] | null; page: number }
export type OcrPass = {
  name: 'original' | 'corrected' | 'flipped'; page: number; steps: string[]; transform: { corners: number[][] | null; rotation: number; flip: boolean } | null
  width: number; height: number; lines: OcrLine[]; mean_score: number; quality: number; elapsed_ms: number; chosen: boolean; text: string
}
export type Report = {
  extraction: { text: string; method: string; codes: string[]; confidence: number | null; limitations: string[]; lines: OcrLine[]; passes: OcrPass[]; chosen_pass: OcrPass['name'] | null }
  semantic: { status: string; model?: string; reason?: string; candidates: { instance_id: string; family_id: string; cosine_similarity: number }[]; elapsed_ms?: number; limitations?: string[] }
  fusion: Fusion
}
export type IncludableItem = { type: 'instance' | 'family' | 'paper'; id: string }
/** Possible further exposure the examiner may include; never counted as affected. */
export type Related = IncludableItem & {
  reason: 'same_evidence' | 'same_family' | 'same_structure' | 'same_storage_site'; related_to: { type: Scope; id: string }
  form_ids: string[]; batch_ids: string[]; reserve_ids: string[]; candidate_count: number
}
export type Impact = {
  scope_type: Scope; scope_id: string; included: IncludableItem[]; affected_form_ids: string[]; affected_batch_ids: string[]; compromised_reserve_ids: string[]
  affected_centres: { batch_id: string; centre_id: string; name: string; candidate_count: number }[]
  affected_candidate_count: number; total_candidate_count: number; excluded_instance_ids: string[]; excluded_family_ids: string[]
  related: Related[]; related_candidate_count: number
}
export const reasonText: Record<Related['reason'], string> = {
  same_evidence: 'Also in this evidence', same_family: 'Same family, other numbers', same_structure: 'Same arithmetic structure, different wording', same_storage_site: 'Same storage site',
}
export type Decision = { at: string; action: 'confirmed'; scope: { type: Scope; id: string }; sitting_status: 'not_yet_sat' | 'sat' } | { at: string; action: 'included'; items: Included[] }
export type Included = IncludableItem & { reason: Related['reason']; at: string }
export type Incident = {
  id: string; compilation_id: string; status: 'uploaded' | 'investigating' | 'confirmed' | 'planned' | 'resolved'; created_at: string
  evidence: { sha256: string; filename: string; mime_type: string; bytes: number }
  timing: { first_seen_at: string; submitted_at: string; sitting_starts_at: string; sitting_ends_at: string; position: 'before_sitting' | 'during_sitting' | 'after_sitting' }
  report: Report | null; scope: { type: Scope; id: string } | null; sitting_status?: 'not_yet_sat' | 'sat'; impact: Impact | null; resolved_by?: string
  included?: Included[]; decisions?: Decision[]
}
export type Shortage = { objective_id: string; marks: number; needed: number; available: number }
export type Plan = Impact & {
  id: string; incident_id: string; kind: 'reserve' | 'replacement' | 'resit'; applied: boolean; created_at: string
  status: 'reserve_available' | 'recompilation_available' | 'intervention_required' | 'no_primary_affected' | 'resit_scope'; reason: string
  assignments: { batch_id: string; superseded_form_id: string; reserve_form_id?: string; replacement_form_id?: string }[]
  eligible_reserve_ids?: string[]; shortages?: Shortage[]; replacement_compilation?: Compilation
}
export type Deployment = { compilation_id: string; batch_id: string; original_form_id: string; active_form_id: string; superseded_form_ids: string[]; history: { plan_id: string; from: string; to: string; at: string }[] }
export type Scenario = Omit<ScenarioResponse, 'incidents' | 'recovery_plans' | 'deployments' | 'state'> & {
  incidents: Incident[]; recovery_plans: Plan[]; deployments: Deployment[]; state: { compilation_id: string; version: number; replacement_ids: string[] } | null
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
      return data as unknown as Scenario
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
  const reserve = formId.match(/-reserve-(\d+)$/)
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
  return hours < 24 ? `${hours} h ago` : new Date(iso).toLocaleDateString('en-MY', { day: 'numeric', month: 'short' })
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
  for (const form of scenario.active?.forms ?? []) {
    const n = form.instances.findIndex((item) => item.id === instanceId)
    if (n < 0) continue
    const name = paperName(scenario, form.id)
    return `Question ${n + 1} on ${name.startsWith('Reserve') ? name : `the ${name}`}`
  }
  return `Question ${shortId(instanceId)}`
}
