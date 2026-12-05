import { describe, expect, it } from 'vitest'
import prepared from './incident-prepared.json'
import { buildRoles, coordinate, hashInput, PROMPT_CONTRACT_VERSION, preparedReview, reviewInput, ROLES, ROLE_IDS, validateReview, type PreparedEntry, type Role } from './incident-agents'

const entries = prepared as PreparedEntry[]
const roleOf = (entry: PreparedEntry): Role => ({ id: entry.role, ...ROLES[entry.role], facts: entry.input.facts })

describe('validateReview', () => {
  const role = roleOf(entries[0])
  const [first] = role.facts
  it('accepts fact ids and an allowed action', () => expect(validateReview(role, { focus: first.id, supporting: [first.id], action: role.allowed[0] })).toBe(true))
  it('rejects an invented fact id', () => expect(validateReview(role, { focus: 'invented', supporting: [first.id], action: role.allowed[0] })).toBe(false))
  it('rejects an invented supporting id', () => expect(validateReview(role, { focus: first.id, supporting: ['invented'], action: role.allowed[0] })).toBe(false))
  it('rejects an action outside the role', () => expect(validateReview(role, { focus: first.id, supporting: [first.id], action: ROLES.recovery.allowed[0] })).toBe(false))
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
  it('leave a specialist on service findings when no entry matches', async () => {
    const facts = { audit: [], forensics: [], impact: [], recovery: [{ id: 'reserve', label: 'Other', detail: 'Other' }] }
    expect(await coordinate(buildRoles(facts))).toEqual({})
  })
  it('are applied by the coordinator only to specialists with facts', async () => {
    const facts = Object.fromEntries(ROLE_IDS.map(id => [id, id === 'audit' ? entries.find(e => e.role === id)!.input.facts : []])) as Parameters<typeof buildRoles>[0]
    expect(Object.keys(await coordinate(buildRoles(facts)))).toEqual(['audit'])
  })
})
