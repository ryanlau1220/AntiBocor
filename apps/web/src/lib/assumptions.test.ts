import { describe, expect, it } from 'vitest'
import { assumptionLabels, missing, unconfirmed } from './assumptions'

describe('missing', () => {
  it('lists every required assumption while nothing is confirmed', () => {
    expect(missing(['reserve_available', 'reserve_separately_protected', 'delivery_feasible'], unconfirmed)).toEqual(['reserve_available', 'reserve_separately_protected', 'delivery_feasible'])
  })

  it('ignores confirmed and unrequired assumptions', () => {
    const value = { ...unconfirmed, reserve_available: true, delivery_feasible: true }
    expect(missing(['printing_feasible', 'delivery_feasible'], value)).toEqual(['printing_feasible'])
    expect(missing(['reserve_available'], value)).toEqual([])
  })

  it('has a label for every assumption', () => {
    expect(Object.keys(assumptionLabels).sort()).toEqual(Object.keys(unconfirmed).sort())
  })
})
