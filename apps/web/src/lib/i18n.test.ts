import { describe, expect, it } from 'vitest'
import { messages } from './i18n'

type Leaf = string | ((...args: unknown[]) => string)

function leaves(tree: object, prefix = ''): [string, Leaf][] {
  return Object.entries(tree).flatMap(([key, value]): [string, Leaf][] =>
    value && typeof value === 'object' ? leaves(value, `${prefix}${key}.`) : [[`${prefix}${key}`, value as Leaf]],
  )
}

const en = leaves(messages.en)
const ms = leaves(messages.ms)

describe('interface dictionary', () => {
  it('has the same key paths and leaf types in BM and EN', () => {
    expect(ms.map(([path, value]) => [path, typeof value])).toEqual(en.map(([path, value]) => [path, typeof value]))
  })

  it.each([...en.map(([path, value]) => ['en', path, value] as const), ...ms.map(([path, value]) => ['ms', path, value] as const)])('%s %s is never empty', (_locale, _path, value) => {
    if (typeof value === 'string') return expect(value.trim()).not.toBe('')
    for (const sample of [0, 1, 3560]) expect(value(...Array(value.length).fill(sample)).trim()).not.toBe('')
  })

  it('uses Malay stage labels in BM navigation', () => {
    const english = Object.values(messages.en.nav).filter((label) => label !== messages.en.nav.label)
    for (const label of Object.values(messages.ms.nav)) for (const word of english) expect(label).not.toContain(word)
  })
})
