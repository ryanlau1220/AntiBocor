import { afterEach, describe, expect, it, vi } from 'vitest'
import { ARTIFACT } from '@/lib/local-ai/artifact'
import prepared from './incident-prepared.json'
import { buildRoles, cachedReview, coordinate, hashInput, PROMPT_CONTRACT_VERSION, preparedReview, reviewInput, ROLES, ROLE_IDS, validateReview, type PreparedEntry, type Role } from './incident-agents'

const entries = prepared as PreparedEntry[]
const roleOf = (entry: PreparedEntry): Role => buildRoles({ audit: [], forensics: [], impact: [], recovery: [], [entry.role]: entry.input.facts }).find(r => r.id === entry.role)!

describe('validateReview', () => {
  const role = roleOf(entries[0])
  const [first] = role.facts
  it('accepts fact ids and an allowed action', () => expect(validateReview(role, { focus: first.id, supporting: [first.id], action: role.allowed[0] })).toBe(true))
  it('rejects an invented fact id', () => expect(validateReview(role, { focus: 'invented', supporting: [first.id], action: role.allowed[0] })).toBe(false))
  it('rejects an invented supporting id', () => expect(validateReview(role, { focus: first.id, supporting: ['invented'], action: role.allowed[0] })).toBe(false))
  it('rejects an action outside the role', () => expect(validateReview(role, { focus: first.id, supporting: [first.id], action: ROLES.recovery.allowed[0] })).toBe(false))
  it('excludes reserve and scope actions when the services do not establish eligibility', () => {
    const roles = buildRoles({ audit: [], impact: [], forensics: [{ id: 'lead', label: 'Review', detail: 'No match', available: false }], recovery: [{ id: 'reserve', label: 'Unavailable', detail: 'No eligible reserve', available: false }] })
    expect(roles.find(r => r.id === 'forensics')!.allowed).not.toContain('confirm_scope')
    expect(roles.find(r => r.id === 'recovery')!.allowed).not.toContain('review_reserve')
  })
  it('uses a delivery review after recovery is applied', () => {
    const role = buildRoles({ audit: [], forensics: [], impact: [], recovery: [{ id: 'applied', label: 'Applied', detail: 'Updated' }] }).find(r => r.id === 'recovery')!
    expect(role.allowed).toEqual(['review_delivery'])
  })
})

describe('prepared reviews', () => {
  it('hold one entry per specialist', () => expect(entries.map(e => e.role).sort()).toEqual([...ROLE_IDS].sort()))
  it.each(entries)('$role entry matches its input, the current contract and a valid review', async entry => {
    const role = roleOf(entry)
    expect(entry.contract).toBe(PROMPT_CONTRACT_VERSION)
    expect(entry.digest).toMatch(/^[0-9a-f]{64}$/)
    expect(reviewInput(role)).toEqual(entry.input)
    expect(await hashInput(entry.input)).toBe(entry.inputHash)
    expect(validateReview(role, entry.review)).toBe(true)
    expect(await preparedReview(role)).toMatchObject({ ...entry.review, source: 'prepared-ai', model: entry.model })
  })
  it('miss when any fact changes', async () => {
    const role = roleOf(entries[0])
    const changed = { ...role, facts: role.facts.map((f, i) => i ? f : { ...f, detail: f.detail + ' ' }) }
    expect(await preparedReview(changed)).toBeNull()
  })
  it('reuses prepared priorities when positive reference counts vary without changing their decision categories', async () => {
    const audit = roleOf(entries.find(e => e.role === 'audit')!)
    const impact = roleOf(entries.find(e => e.role === 'impact')!)
    expect(await preparedReview({ ...audit, facts: audit.facts.map(f => f.id === 'fairness' ? { ...f, detail: f.detail.replace('13 advisory', '12 advisory') } : f) })).toMatchObject({ source: 'prepared-ai' })
    expect(await preparedReview({ ...impact, facts: impact.facts.map(f => f.id === 'related' ? { ...f, detail: f.detail.replace('760 candidates', '1,160 candidates') } : f) })).toMatchObject({ source: 'prepared-ai' })
  })
  it('rejects profiles when a decision-relevant count crosses zero or reserve eligibility changes', async () => {
    const audit = roleOf(entries.find(e => e.role === 'audit')!)
    const impact = roleOf(entries.find(e => e.role === 'impact')!)
    const recovery = roleOf(entries.find(e => e.role === 'recovery')!)
    expect(await preparedReview({ ...audit, facts: audit.facts.map(f => f.id === 'fairness' ? { ...f, detail: f.detail.replace('13 advisory', '0 advisory') } : f) })).toBeNull()
    expect(await preparedReview({ ...impact, facts: impact.facts.map(f => f.id === 'related' ? { ...f, detail: f.detail.replace('760 candidates', '0 candidates') } : f) })).toBeNull()
    expect(await preparedReview({ ...recovery, facts: recovery.facts.map(f => f.id === 'reserve' ? { ...f, detail: f.detail.replace('2 eligible', '1 eligible') } : f) })).toBeNull()
  })
  it('leave a specialist on service findings when no entry matches', async () => {
    const facts = { audit: [], forensics: [], impact: [], recovery: [{ id: 'reserve', label: 'Other', detail: 'Other' }] }
    expect(await coordinate(buildRoles(facts))).toEqual({})
  })
  it('are applied by the coordinator only to specialists with facts', async () => {
    const facts = Object.fromEntries(ROLE_IDS.map(id => [id, id === 'audit' ? entries.find(e => e.role === id)!.input.facts : []])) as Parameters<typeof buildRoles>[0]
    expect(Object.keys(await coordinate(buildRoles(facts)))).toEqual(['audit'])
  })
})

describe('cached reviews', () => {
  const store = new Map<string, string>()
  vi.stubGlobal('localStorage', { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) })
  afterEach(() => store.clear())
  const role = roleOf(entries[0])
  const live = { focus: role.facts[0].id, supporting: [role.facts[0].id], action: role.allowed[0], source: 'live-ai', model: ARTIFACT.id }
  const keyOf = async (r: Role) => `antibocor:incident-review:v${PROMPT_CONTRACT_VERSION}:${ARTIFACT.revision}:${await hashInput(reviewInput(r))}`
  it('return a stored live review as cached AI for the exact input', async () => {
    store.set(await keyOf(role), JSON.stringify(live))
    expect(await cachedReview(role)).toMatchObject({ focus: live.focus, source: 'cached-ai', model: ARTIFACT.id })
  })
  it('are not reused when any fact changes', async () => {
    store.set(await keyOf(role), JSON.stringify(live))
    expect(await cachedReview({ ...role, facts: role.facts.map((f, i) => i ? f : { ...f, detail: f.detail + ' ' }) })).toBeNull()
  })
  it('are not reused from another model, or when the stored review is no longer valid', async () => {
    store.set(await keyOf(role), JSON.stringify({ ...live, model: 'other-model' }))
    expect(await cachedReview(role)).toBeNull()
    store.set(await keyOf(role), JSON.stringify({ ...live, action: 'invented_action' }))
    expect(await cachedReview(role)).toBeNull()
  })
  it('never promote a test fixture to cached AI', async () => {
    store.set(await keyOf(role), JSON.stringify({ ...live, source: 'test-fixture' }))
    expect(await cachedReview(role)).toBeNull()
  })
})
