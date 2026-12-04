import { useEffect, useState, type ComponentProps, type ReactNode } from 'react'
import { validateSurface } from '@/lib/a2ui'

// Text renders as plain text, never HTML, links or images.
function PlainText({ markdown }: { markdown: string }) {
  return <span>{markdown.replace(/\\([\\`*_{}[\]()<>#+.!|~-])/g, '$1')}</span>
}

export function A2uiSurface({ messages }: { messages: unknown[] | null }) {
  const [view, setView] = useState<ReactNode>(null)
  useEffect(() => {
    let cancelled = false
    let dispose = () => {}
    setView(null)
    if (!messages?.length) return
    void (async () => {
      try {
        const accepted = validateSurface(messages)
        const [{ MessageProcessor }, { basicCatalog }, { A2uiSurface: Surface, MarkdownComponentContext }] = await Promise.all([import('@a2ui/web_core'), import('@a2ui/web_core/catalogs/basic/v1'), import('@a2ui/react')])
        if (cancelled) return
        const processor = new MessageProcessor([basicCatalog])
        dispose = () => processor.dispose()
        processor.processMessages(accepted.messages)
        const surface = processor.model.surfacesMap.get(accepted.surfaceId)
        if (!surface) throw new Error('No surface')
        setView(<MarkdownComponentContext.Provider value={PlainText}><Surface surface={surface as unknown as ComponentProps<typeof Surface>['surface']} /></MarkdownComponentContext.Provider>)
      } catch {
        if (!cancelled) setView(<p role="alert" className="text-sm text-compromise">The review surface failed validation and was not rendered.</p>)
      }
    })()
    return () => {
      cancelled = true
      dispose()
    }
  }, [messages])
  if (!view) return null
  return (
    <section aria-label="Agent review surface" className="a2ui-review rounded-lg border bg-card p-4">
      <div className="mb-2 flex items-center justify-between"><p className="eyebrow">Review surface</p><span className="font-mono text-[10px] text-muted-foreground">A2UI 1.0 · read only</span></div>
      {view}
    </section>
  )
}
