import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { AuthorIcon, CompileIcon, DetectIcon, LeakIcon, RecoverIcon, VaultIcon } from './icons'

const icons = { VaultIcon, AuthorIcon, CompileIcon, DetectIcon, RecoverIcon, LeakIcon }

describe('brand icons', () => {
  for (const [name, Icon] of Object.entries(icons)) {
    it(`${name} renders a stroked 24x24 svg with content`, () => {
      const html = renderToStaticMarkup(createElement(Icon))
      expect(html.match(/<svg/g)).toHaveLength(1)
      expect(html).toContain('stroke-width="2"')
      expect(html).toContain('stroke="currentColor"')
      expect(html).toContain('viewBox="0 0 24 24"')
      expect(html).toMatch(/<svg[^>]*>.+<\/svg>/)
      expect(renderToStaticMarkup(createElement(Icon, { 'aria-hidden': 'true' }))).toContain('aria-hidden="true"')
    })
  }
})
