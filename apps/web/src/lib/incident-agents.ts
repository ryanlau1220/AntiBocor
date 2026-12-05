import { ARTIFACT } from '@/lib/local-ai/artifact'
import { localAi } from '@/lib/local-ai/store'
import prepared from './incident-prepared.json'

export type Finding = { id: string; label: string; detail: string; msLabel?:string; msDetail?:string }
export type Role = { id: string; name: string; mission: string; facts: Finding[]; allowed?:string[]; profile?:string }
export type AgentReview = { focus: string; supporting: string[]; action: string; source: 'browser-ai' | 'cached-ai' | 'prepared-ai' | 'test-fixture'; model: string }
const actions: Record<string,string[]> = {
  audit: ['review_flags','retain_blueprint'],
  forensics: ['confirm_scope','inspect_limits'],
  impact: ['contain_scope','review_related'],
  recovery: ['review_reserve','confirm_logistics'],
}
export function reviewInput(role: Role) {
  const facts = role.facts.map(({id,label,detail})=>({id,label,detail}))
  const allowed = role.allowed ?? actions[role.id] ?? []
  return { version: 3, role: role.id, mandate: role.mission, facts, allowed_actions: allowed,
    instruction: 'Select the most decision-relevant fact, supporting fact IDs, and the appropriate advisory action. Never assume authorization. Use only the provided facts and action IDs.' }
}
export function validateReview(role: Role, value: unknown): value is Pick<AgentReview,'focus'|'supporting'|'action'> {
  if (!value || typeof value !== 'object') return false
  const r = value as AgentReview
  const ids = new Set(role.facts.map(f => f.id))
  return ids.has(r.focus) && Array.isArray(r.supporting) && r.supporting.length >= 1 && r.supporting.length <= 3
    && r.supporting.every(id => ids.has(id)) && (role.allowed ?? actions[role.id] ?? []).includes(r.action)
}
async function cacheKey(role: Role, context: string) {
  const input = JSON.stringify({ context, ...reviewInput(role) })
  return 'antibocor:incident-review:v3:' + ARTIFACT.revision + ':' + Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(input))), b => b.toString(16).padStart(2,'0')).join('')
}
type Prepared = {profile:string; model:string; digest:string; review:unknown}
export function preparedReview(role:Role):AgentReview|null {
  // These are explicitly reference-case AI recommendations, not a replay of
  // arbitrary live facts. Apply only on the same bounded decision profile.
  const item=(prepared as Prepared[]).find(x=>x.profile===role.profile)
  if(!item || !validateReview(role,item.review)) return null
  return {...item.review,source:'prepared-ai',model:item.model}
}
export async function cachedReview(role: Role, context: string): Promise<AgentReview | null> {
  try {
    const cached = JSON.parse(localStorage.getItem(await cacheKey(role,context)) ?? 'null') as AgentReview | null
    return cached && validateReview(role,cached) && cached.model === ARTIFACT.id && cached.source === 'browser-ai' ? {...cached,source:'cached-ai'} : null
  } catch { return null }
}
export async function reviewRole(role: Role, context: string, signal: AbortSignal): Promise<AgentReview> {
  const cached = await cachedReview(role, context)
  if (cached) return cached
  const ids = role.facts.map(f => f.id)
  const result = await localAi().generate({
    run_id: crypto.randomUUID(), stage:'wording', attempt:1, prompt:JSON.stringify(reviewInput(role)),
    json_schema:{type:'object',properties:{focus:{type:'string',enum:ids},supporting:{type:'array',items:{type:'string',enum:ids},minItems:1,maxItems:3},action:{type:'string',enum:role.allowed ?? actions[role.id]}},required:['focus','supporting','action'],additionalProperties:false},
    max_tokens:120,temperature:0,seed:42,expires_at:new Date(Date.now()+60000).toISOString(),
  },signal)
  if(result.error) throw new Error(result.error)
  const parsed:unknown=JSON.parse(result.text.replace(/^\s*<think>\s*<\/think>\s*/,''))
  if(!validateReview(role,parsed)) throw new Error('Unsupported specialist conclusion.')
  const review:AgentReview={focus:parsed.focus,supporting:parsed.supporting,action:parsed.action,source:result.model.runtime==='mock'?'test-fixture':'browser-ai',model:result.model.id}
  if(review.source==='browser-ai' && result.model.id===ARTIFACT.id && !import.meta.env.VITE_LOCAL_AI_HOST) {
    try {localStorage.setItem(await cacheKey(role,context),JSON.stringify(review))} catch { /* storage unavailable */ }
  }
  return review
}
