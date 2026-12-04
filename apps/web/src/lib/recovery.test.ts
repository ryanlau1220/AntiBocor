import { describe, expect, it } from 'vitest'
import { mytSitting, previewCounts, shortageGap, timingSourceLabel } from './recovery'

const question = (change: 'retained' | 'renumbered' | 'replaced') => ({
  number: 1, objective_id: 'o', marks: 2, before_instance_id: 'a', after_instance_id: 'b', before_family_id: 'f', after_family_id: 'g', change, exposed: false,
})

describe('previewCounts', () => {
  it('counts each kind of change on one paper', () => {
    expect(previewCounts({ questions: [question('retained'), question('replaced'), question('replaced'), question('renumbered')] })).toEqual({ retained: 1, renumbered: 1, replaced: 2 })
  })
  it('is all zero for an empty paper', () => {
    expect(previewCounts({ questions: [] })).toEqual({ retained: 0, renumbered: 0, replaced: 0 })
  })
})

describe('timingSourceLabel', () => {
  it('says where each time comes from', () => {
    expect(timingSourceLabel('user_entered')).toBe('User-entered')
    expect(timingSourceLabel('computed')).toBe('Computed from the recorded sitting')
    expect(timingSourceLabel('undetermined')).toBe('Undetermined')
  })
})

describe('mytSitting', () => {
  it('reads datetime-local values as Malaysia time', () => {
    expect(mytSitting(' MATH-2 ', '2026-12-21T08:00', '2026-12-21T10:30')).toEqual({ paper_code: 'MATH-2', starts_at: '2026-12-21T08:00:00+08:00', ends_at: '2026-12-21T10:30:00+08:00' })
  })
})

describe('shortageGap', () => {
  it('is the families still needed and never negative', () => {
    expect(shortageGap({ needed: 3, available: 1 })).toBe(2)
    expect(shortageGap({ needed: 1, available: 2 })).toBe(0)
  })
})
