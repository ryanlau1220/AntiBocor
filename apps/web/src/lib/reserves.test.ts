import { describe, expect, it } from 'vitest'
import { reservesNeeded, toggleReserve } from './reserves'
describe('reservesNeeded', () => {
  it('needs one reserve for each affected primary paper', () => {
    expect(reservesNeeded({ affected_form_ids: ['north-1', 'north-2'], compromised_reserve_ids: [] })).toBe(2)
  })
  it('does not count compromised reserves as papers to replace', () => {
    expect(reservesNeeded({ affected_form_ids: ['north-1', 'reserve-1'], compromised_reserve_ids: ['reserve-1'] })).toBe(1)
  })
})
describe('toggleReserve', () => {
  it('replaces the choice when one reserve is needed', () => {
    expect(toggleReserve(['reserve-1'], 'reserve-2', 1)).toEqual(['reserve-2'])
  })
  it('collects one reserve per paper of a two-paper exposure', () => {
    const first = toggleReserve([], 'reserve-1', 2)
    expect(first).toEqual(['reserve-1'])
    const both = toggleReserve(first, 'reserve-2', 2)
    expect(both).toEqual(['reserve-1', 'reserve-2'])
    expect(toggleReserve(both, 'reserve-3', 2)).toEqual(both)
  })
  it('removes a reserve the operator unticks', () => {
    expect(toggleReserve(['reserve-1', 'reserve-2'], 'reserve-1', 2)).toEqual(['reserve-2'])
  })
})
