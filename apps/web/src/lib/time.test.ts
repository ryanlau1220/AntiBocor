import { describe, expect, it } from 'vitest'
import { formatMyt } from './time'

describe('formatMyt', () => {
  it('shows Malaysia time whatever the device zone', () => {
    expect(formatMyt('2026-12-04T16:30:00Z')).toMatch(/^5 Dec 2026, 12:30\s?am MYT$/i)
  })
  it('keeps an unreadable value as recorded', () => {
    expect(formatMyt('not a date')).toBe('not a date')
  })
  it('uses the Malay locale on request', () => {
    expect(formatMyt('2026-12-04T04:00:00Z', 'ms')).toMatch(/MYT$/)
  })
})
