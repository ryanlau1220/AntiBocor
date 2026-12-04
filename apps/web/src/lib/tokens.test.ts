import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const css = readFileSync(new URL('../style.css', import.meta.url), 'utf8')
const root = css.match(/:root\s*\{([^}]*)\}/)?.[1] ?? ''
const tokens = Object.fromEntries([...root.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})\s*;/gi)].map(([, name, hex]) => [name, hex]))

function luminance(hex: string) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrast(a: string, b: string) {
  const [light, dark] = [luminance(tokens[a]), luminance(tokens[b])].sort((x, y) => y - x)
  return (light + 0.05) / (dark + 0.05)
}

const surfaces = ['canvas', 'sheet']
const pairs: [string, string, number][] = [
  ...['ink', 'ink-soft', 'verified', 'compromise', 'uncertain'].flatMap((text) => surfaces.map((surface): [string, string, number] => [text, surface, 4.5])),
  ...['verified', 'compromise', 'uncertain'].map((status): [string, string, number] => [status, `${status}-soft`, 4.5]),
  ['sheet', 'ink', 4.5],
  ...['control', 'ink'].flatMap((edge) => surfaces.map((surface): [string, string, number] => [edge, surface, 3])),
]

describe('design tokens', () => {
  it('defines every token the checks use as a hex colour', () => {
    for (const [a, b] of pairs) {
      expect(tokens[a], a).toMatch(/^#[0-9a-f]{6}$/i)
      expect(tokens[b], b).toMatch(/^#[0-9a-f]{6}$/i)
    }
  })

  it.each(pairs)('%s on %s meets %s:1', (a, b, minimum) => {
    expect(contrast(a, b)).toBeGreaterThanOrEqual(minimum)
  })
})
