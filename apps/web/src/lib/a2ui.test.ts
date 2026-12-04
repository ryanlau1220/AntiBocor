import { describe, expect, it } from 'vitest'
import { validateSurface } from './a2ui'

const catalogId = 'https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json'
const surfaceId = 'review_0123456789abcdef'

type Component = Record<string, unknown> & { id: string }

const tree: Component[] = [
  { id: 'root', component: 'Column', children: ['card'] },
  { id: 'card', component: 'Card', child: 'body' },
  { id: 'body', component: 'Column', children: ['title', 'facts', 'rule'] },
  { id: 'title', component: 'Text', text: 'Draft demo.linear.006', variant: 'caption' },
  { id: 'facts', component: 'Row', children: ['marks', 'language'] },
  { id: 'marks', component: 'Text', text: '4 marks' },
  { id: 'language', component: 'Text', text: 'BM and EN' },
  { id: 'rule', component: 'Divider' },
]

function surface(components: Component[] = tree, { create = surfaceId, update = surfaceId, catalog = catalogId } = {}) {
  return [
    { version: '1.0', createSurface: { surfaceId: create, catalogId: catalog } },
    { version: '1.0', updateComponents: { surfaceId: update, components } },
  ]
}

/** The tree with one component replaced by id. */
const replace = (id: string, component: Component) => tree.map((c) => (c.id === id ? component : c))

describe('validateSurface', () => {
  it('accepts a read-only tree and returns its surface id', () => {
    const accepted = validateSurface(surface())
    expect(accepted.surfaceId).toBe(surfaceId)
    expect(accepted.messages).toHaveLength(2)
  })

  it('rejects one or three messages', () => {
    const [create, update] = surface()
    expect(() => validateSurface([create])).toThrow('Expected two A2UI messages')
    expect(() => validateSurface([create, update, update])).toThrow('Expected two A2UI messages')
  })

  it('rejects another catalog', () => expect(() => validateSurface(surface(tree, { catalog: 'https://example.com/catalog.json' }))).toThrow())

  it('rejects a surface id outside the review format', () => expect(() => validateSurface(surface(tree, { create: 'review_xyz', update: 'review_xyz' }))).toThrow())

  it('rejects components for another surface', () => expect(() => validateSurface(surface(tree, { update: 'review_fedcba9876543210' }))).toThrow('Surface mismatch'))

  it('rejects a root that is not a Column', () => expect(() => validateSurface(surface(replace('root', { id: 'root', component: 'Row', children: ['card'] })))).toThrow('Invalid root'))

  it('rejects duplicate ids', () => expect(() => validateSurface(surface([...tree, { id: 'rule', component: 'Divider' }]))).toThrow('Invalid root'))

  it('rejects a child listed twice', () => expect(() => validateSurface(surface(replace('facts', { id: 'facts', component: 'Row', children: ['marks', 'marks'] })))).toThrow('Not a tree'))

  it('rejects a missing child', () => expect(() => validateSurface(surface(replace('root', { id: 'root', component: 'Column', children: ['card', 'ghost'] })))).toThrow('Not a tree'))

  it('rejects an unreachable component', () => expect(() => validateSurface(surface([...tree, { id: 'stray', component: 'Text', text: 'Not linked' }]))).toThrow('Detached components'))

  it('rejects a component outside the read-only catalog', () => expect(() => validateSurface(surface(replace('rule', { id: 'rule', component: 'Button', child: 'marks' })))).toThrow())

  it('rejects an extra property', () => expect(() => validateSurface(surface(replace('marks', { id: 'marks', component: 'Text', text: '4 marks', url: 'https://example.com' })))).toThrow())

  it('rejects a Text over 1,500 characters', () => expect(() => validateSurface(surface(replace('marks', { id: 'marks', component: 'Text', text: 'x'.repeat(1501) })))).toThrow())

  it('rejects fewer than two components', () => expect(() => validateSurface(surface([{ id: 'root', component: 'Column', children: [] }]))).toThrow())
})
