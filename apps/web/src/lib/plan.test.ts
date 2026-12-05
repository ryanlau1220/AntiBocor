import { describe, expect, it } from 'vitest'
import { authoringSearch, inventorySnapshotKey, proofText } from './plan'
import type { Scenario } from './api'

describe('inventory plan helpers', () => {
  it('carries the objective and a single authorable kind into Studio', () => {
    expect(authoringSearch({ objective_id: 'relations.variation', kinds: ['multiple_choice'] })).toEqual({ objective: 'relations.variation', format: 'multiple_choice' })
    expect(authoringSearch({ objective_id: 'relations.variation', kinds: [] })).toEqual({ objective: 'relations.variation' })
    expect(authoringSearch({ objective_id: 'relations.variation', kinds: ['numeric', 'multiple_choice'] })).toEqual({ objective: 'relations.variation' })
    expect(authoringSearch({ objective_id: 'measurement.motion', kinds: ['structured'] })).toEqual({ objective: 'measurement.motion' })
  })
  it('never calls an unproven result a proof', () => {
    expect(proofText({ verdict: 'not_run' })).toBe('Solver not run')
    expect(proofText({ verdict: 'feasible' })).toContain('not proven')
    expect(proofText({ verdict: 'unknown' })).toContain('could not decide')
  })
  it('changes the proof key when inventory changes without changing its size or the scenario changes', () => {
    const scenario = { scenario: { id: 'a' }, state: { version: 1 }, blueprint: { version: 1 }, network: {}, families: [{ family_id: 'one', version: 1 }], incidents: [], compilation: null } as unknown as Scenario
    const original = inventorySnapshotKey(scenario, [])
    expect(inventorySnapshotKey({ ...scenario, families: [{ ...scenario.families[0], version: 2 }] }, [])).not.toBe(original)
    expect(inventorySnapshotKey({ ...scenario, scenario: { ...scenario.scenario, id: 'b' } }, [])).not.toBe(original)
  })
})
