import { ARTIFACT } from '@/lib/local-ai/artifact'
import { localAi } from '@/lib/local-ai/store'
import type { Finding } from './incident-facts'
import prepared from './incident-prepared.json'
/** Bump whenever a mandate, instruction, schema or action list changes; it invalidates every prepared and cached review. */
export const PROMPT_CONTRACT_VERSION = 5
export type RoleId = 'audit' | 'forensics' | 'impact' | 'recovery'
export type Role = { id: RoleId; mission: string; tool: string; allowed: string[]; facts: Finding[] }
export type AgentReview = { focus: string; supporting: string[]; action: string; source: 'prepared-ai' | 'cached-ai' | 'live-ai' | 'test-fixture'; model: string }
/** What each specialist is for, the deterministic service whose output it reads, and the advisory actions it may recommend. */
export const ROLES: Record<RoleId, Omit<Role, 'id' | 'facts'>> = {
  audit: { mission: 'Prioritize assessment integrity and structural comparability.', tool: 'compilation and fairness review', allowed: ['review_flags', 'retain_blueprint'] },
  forensics: { mission: 'Prioritize evidence-backed attribution and uncertainty.', tool: 'forensic fusion report', allowed: ['confirm_scope', 'inspect_limits'] },
  impact: { mission: 'Prioritize candidate exposure and related risks.', tool: 'impact preview', allowed: ['contain_scope', 'review_related'] },
  recovery: { mission: 'Prioritize eligible reserves and operational constraints.', tool: 'recovery options comparison', allowed: ['review_reserve', 'confirm_logistics', 'review_delivery'] },
}
export const ROLE_IDS = Object.keys(ROLES) as RoleId[]
export function buildRoles(facts: Record<RoleId, Finding[]>): Role[] {
  return ROLE_IDS.map(id => ({ id, ...ROLES[id],
    allowed: ROLES[id].allowed.filter(action =>
      !(action === 'review_reserve' && !facts.recovery.find(f => f.id === 'reserve')?.available)
      && !(action === 'confirm_scope' && !facts.forensics.find(f => f.id === 'lead')?.available)
      && !(action === 'confirm_logistics' && facts.recovery.some(f => f.id === 'applied'))
      && !(action === 'review_delivery' && !facts.recovery.some(f => f.id === 'applied'))),
    facts: facts[id] }))
}
export function reviewInput(role: Role) {
  return { version: PROMPT_CONTRACT_VERSION, role: role.id, mandate: role.mission, tool: role.tool, facts: role.facts, allowed_actions: role.allowed,
    instruction: 'Select the most decision-relevant fact, supporting fact IDs, and the appropriate advisory action. Never assume authorization. Use only the provided facts and action IDs.' }
}
export function reviewSchema(role: Role) {
  const ids = role.facts.map(f => f.id)
  return { type: 'object', properties: { focus: { type: 'string', enum: ids }, supporting: { type: 'array', items: { type: 'string', enum: ids }, minItems: 1, maxItems: 3 }, action: { type: 'string', enum: role.allowed } }, required: ['focus', 'supporting', 'action'], additionalProperties: false }
}
export function validateReview(role: Role, value: unknown): value is Pick<AgentReview, 'focus' | 'supporting' | 'action'> {
  if (!value || typeof value !== 'object') return false
  const r = value as AgentReview
  const ids = new Set(role.facts.map(f => f.id))
  return ids.has(r.focus) && Array.isArray(r.supporting) && r.supporting.length >= 1 && r.supporting.length <= 3
    && r.supporting.every(id => ids.has(id)) && role.allowed.includes(r.action)
}
function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(',')}]`
  if (value && typeof value === 'object') return `{${Object.entries(value).sort(([a], [b]) => a < b ? -1 : 1).map(([k, v]) => `${JSON.stringify(k)}:${canonical(v)}`).join(',')}}`
  return JSON.stringify(value)
}
/** SHA-256 of the key-sorted review input; the input carries the contract version. */
export async function hashInput(input: unknown) {
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(canonical(input)))), b => b.toString(16).padStart(2, '0')).join('')
}
export type PreparedEntry = { role: RoleId; model: string; digest: string; contract: number; inputHash: string; createdAt: string; input: ReturnType<typeof reviewInput>; review: Pick<AgentReview, 'focus' | 'supporting' | 'action'> }
/** Prepared reviews select fact IDs, never numeric claims. Match only known service-generated
 * facts by their decision-relevant categories; all other wording remains an exact match.
 * Exact inference caches continue to use the complete, unmodified input. */
function decisionProfile(input: ReturnType<typeof reviewInput>) {
  const bucket = (value: string, multiple: boolean) => {
    const count = Number(value.replaceAll(',', ''))
    return count === 0 ? 'zero' : multiple && count === 1 ? 'one' : multiple ? 'multiple' : 'positive'
  }
  const facts = input.facts.map(fact => {
    let { label, detail } = fact
    if (input.role === 'audit' && fact.id === 'papers') detail = detail.replace(/^(\d+) compiled forms under a shared blueprint\.$/, (_, n) => `${bucket(n, true)} compiled forms under a shared blueprint.`)
    if (input.role === 'audit' && fact.id === 'fairness') detail = detail.replace(/^(\d+) advisory flags; difficulty is not empirically calibrated\.$/, (_, n) => `${bucket(n, false)} advisory flags; difficulty is not empirically calibrated.`)
    if (input.role === 'impact' && fact.id === 'affected') {
      label = label.replace(/^([\d,]+) potentially affected$/, (_, n) => `${bucket(n, false)} potentially affected`)
      detail = detail.replace(/^(\d+) centres depend on the selected exposure\.$/, (_, n) => `${bucket(n, true)} centres depend on the selected exposure.`)
    }
    if (input.role === 'impact' && fact.id === 'related') detail = detail.replace(/^([\d,]+) candidates in related exposure; not counted as confirmed\.$/, (_, n) => `${bucket(n, false)} candidates in related exposure; not counted as confirmed.`)
    if (input.role === 'recovery' && fact.id === 'reserve') detail = detail.replace(/^(\d+) eligible independent reserves; (\d+) question families excluded; ([\d,]+) candidates would sit a different paper\.$/, (_, eligible, excluded, candidates) => `${bucket(eligible, true)} eligible independent reserves; ${bucket(excluded, false)} question families excluded; ${bucket(candidates, false)} candidates would sit a different paper.`)
    return { ...fact, label, detail }
  })
  return { ...input, facts }
}
export async function preparedReview(role: Role): Promise<AgentReview | null> {
  const profile = canonical(decisionProfile(reviewInput(role)))
  const item = (prepared as PreparedEntry[]).find(x => x.role === role.id && x.contract === PROMPT_CONTRACT_VERSION && canonical(decisionProfile(x.input)) === profile)
  return item && await hashInput(item.input) === item.inputHash && validateReview(role, item.review)
    ? { ...item.review, source: 'prepared-ai', model: item.model } : null
}
async function cacheKey(role: Role) {
  return `antibocor:incident-review:v${PROMPT_CONTRACT_VERSION}:${ARTIFACT.revision}:${await hashInput(reviewInput(role))}`
}
export async function cachedReview(role: Role): Promise<AgentReview | null> {
  try {
    const cached = JSON.parse(localStorage.getItem(await cacheKey(role)) ?? 'null') as AgentReview | null
    return cached && validateReview(role, cached) && cached.model === ARTIFACT.id && cached.source === 'live-ai' ? { ...cached, source: 'cached-ai' } : null
  } catch { return null }
}
/** The coordinator: in stage order, each specialist whose facts exist gets its prepared or cached review; the rest keep the service findings. */
export async function coordinate(roles: Role[]): Promise<Record<string, AgentReview>> {
  const reviews: Record<string, AgentReview> = {}
  for (const role of roles.filter(r => r.facts.length)) {
    const review = await preparedReview(role) ?? await cachedReview(role)
    if (review) reviews[role.id] = review
  }
  return reviews
}
export async function reviewRole(role: Role, signal: AbortSignal): Promise<AgentReview> {
  const cached = await cachedReview(role)
  if (cached) return cached
  const result = await localAi().generate({
    run_id: crypto.randomUUID(), stage: 'wording', attempt: 1, prompt: JSON.stringify(reviewInput(role)),
    json_schema: reviewSchema(role), max_tokens: 120, temperature: 0, seed: 42, expires_at: new Date(Date.now() + 60000).toISOString(),
  }, signal)
  if (result.error) throw new Error(result.error)
  const parsed: unknown = JSON.parse(result.text.replace(/^\s*<think>\s*<\/think>\s*/, ''))
  if (!validateReview(role, parsed)) throw new Error('Unsupported specialist conclusion.')
  const review: AgentReview = { focus: parsed.focus, supporting: parsed.supporting, action: parsed.action, source: result.model.runtime === 'mock' ? 'test-fixture' : 'live-ai', model: result.model.id }
  if (review.source === 'live-ai' && result.model.id === ARTIFACT.id && !import.meta.env.VITE_LOCAL_AI_HOST) {
    try { localStorage.setItem(await cacheKey(role), JSON.stringify(review)) } catch { /* storage unavailable */ }
  }
  return review
}
