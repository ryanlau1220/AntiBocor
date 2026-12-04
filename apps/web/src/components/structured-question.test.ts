import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { RenderedPart, RenderedTable } from '@/client'
import { barHeights } from '@/lib/chart'
import { StructuredBody } from './structured-question'

const text = (ms: string, en = ms) => ({ ms, en })
const table = (display: 'table' | 'bar_chart'): RenderedTable => ({
  display,
  label_header: text('Bahagian', 'Leg'),
  columns: [text('Masa (min)', 'Time (min)')],
  rows: [20, 20, 30].map((value, i) => ({ label: text(`Bahagian ${i + 1}`, `Leg ${i + 1}`), cells: [{ name: `m${i + 1}`, value: String(value) }] })),
  description: text('Carta palang. Bahagian 1: 20; Bahagian 2: 20; Bahagian 3: 30.', 'Bar chart. Leg 1: 20; Leg 2: 20; Leg 3: 30.'),
})
const parts: RenderedPart[] = ['a', 'b'].map((letter) => ({ letter, prompt: text(`Hitung ${letter}.`, `Find ${letter}.`), marks: 2, unknown: letter, relation: `${letter} = 1`, answer: '70', answer_unit: null }))
const render = (t: RenderedTable, showAnswer = false) => renderToStaticMarkup(createElement(StructuredBody, { table: t, parts, showAnswer, answer: (p) => `Answer ${p.answer}` }))

describe('bar geometry', () => {
  it('scales to the largest value like the printed paper', () => {
    expect(barHeights([20, 20, 30], 90)).toEqual([60, 60, 90])
    expect(barHeights([0, 0], 90)).toEqual([0, 0])
  })
})

describe('structured question body', () => {
  it('draws one bar per row with a text description for readers who cannot see it', () => {
    const html = render(table('bar_chart'))
    expect(html.match(/<rect/g)).toHaveLength(3)
    expect(html).toContain('role="img"')
    expect(html).toContain('aria-label="Carta palang. Bahagian 1: 20; Bahagian 2: 20; Bahagian 3: 30. Bar chart.')
  })
  it('renders a table with row and column headers and the same values', () => {
    const html = render(table('table'))
    expect(html).toContain('<caption class="sr-only">')
    expect(html.match(/scope="row"/g)).toHaveLength(3)
    expect(html).toContain('>30</td>')
  })
  it('lists the parts with their marks and shows answers only on request', () => {
    expect(render(table('table'))).toMatch(/\[(<!-- -->)?2(<!-- -->)?\]/)
    expect(render(table('table'))).not.toContain('Answer 70')
    expect(render(table('table'), true).match(/Answer 70/g)).toHaveLength(2)
  })
})
