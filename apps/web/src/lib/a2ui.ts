import { z } from 'zod'

const catalog = 'https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json'
const id = z.string().regex(/^[a-z][a-z0-9_]{0,39}$/)
const weight = z.number().int().min(1).max(4).optional()
const component = z.discriminatedUnion('component', [
  z.object({ id, component: z.literal('Column'), children: z.array(id), weight }).strict(),
  z.object({ id, component: z.literal('Row'), children: z.array(id) }).strict(),
  z.object({ id, component: z.literal('Card'), child: id }).strict(),
  z.object({ id, component: z.literal('Text'), text: z.string().min(1).max(1500), variant: z.enum(['body', 'caption']).optional(), weight }).strict(),
  z.object({ id, component: z.literal('Divider') }).strict(),
])
const create = z.object({ version: z.literal('1.0'), createSurface: z.object({ surfaceId: z.string().regex(/^review_[a-f0-9]{16}$/), catalogId: z.literal(catalog) }).strict() }).strict()
const update = z.object({ version: z.literal('1.0'), updateComponents: z.object({ surfaceId: z.string(), components: z.array(component).min(2).max(100) }).strict() }).strict()

/** Accept only a read-only, single-rooted tree from the fixed basic catalog. */
export function validateSurface(messages: unknown[]) {
  if (messages.length !== 2) throw new Error('Expected two A2UI messages')
  const first = create.parse(messages[0])
  const second = update.parse(messages[1])
  if (first.createSurface.surfaceId !== second.updateComponents.surfaceId) throw new Error('Surface mismatch')
  const byId = new Map(second.updateComponents.components.map((c) => [c.id, c]))
  if (byId.size !== second.updateComponents.components.length || byId.get('root')?.component !== 'Column') throw new Error('Invalid root')
  const seen = new Set(['root'])
  const stack = ['root']
  while (stack.length) {
    const node = byId.get(stack.pop()!)!
    const children = 'children' in node ? node.children : 'child' in node ? [node.child] : []
    for (const child of children) {
      if (!byId.has(child) || seen.has(child)) throw new Error('Not a tree')
      seen.add(child)
      stack.push(child)
    }
  }
  if (seen.size !== byId.size) throw new Error('Detached components')
  return { messages: [first, second], surfaceId: first.createSurface.surfaceId }
}
