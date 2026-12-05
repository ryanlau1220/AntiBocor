import { ZoomIn, ZoomOut, RotateCw, Undo2 } from 'lucide-react'
import { useId, useRef, useState, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { useT } from '@/lib/i18n'

type Props = {
  src: string
  alt: string
  overlays?: ReactNode
  badge?: string
  onImageError?: () => void
}

/** Zoom, pan and rotate the submitted evidence; overlays live in the image's coordinate space and follow the transform. */
export function EvidenceViewer({ src, alt, overlays, badge, onImageError }: Props) {
  const t = useT()
  const helpId = useId()
  const [zoom, setZoom] = useState(1)
  const [rotation, setRotation] = useState(0)
  const [offset, setOffset] = useState({ x: 0, y: 0 })
  const drag = useRef<{ x: number; y: number } | null>(null)
  const onPointerDown = (event: React.PointerEvent) => {
    if (zoom === 1) return
    drag.current = { x: event.clientX - offset.x, y: event.clientY - offset.y }
    event.currentTarget.setPointerCapture(event.pointerId)
  }
  const onPointerMove = (event: React.PointerEvent) => {
    if (!drag.current) return
    setOffset({ x: event.clientX - drag.current.x, y: event.clientY - drag.current.y })
  }
  const onPointerUp = () => { drag.current = null }
  const reset = () => { setZoom(1); setRotation(0); setOffset({ x: 0, y: 0 }) }
  return (
    <div>
      <div className="relative grid place-items-center overflow-hidden bg-muted" style={{ height: 420 }}>
        {badge && <span className="absolute top-2 left-2 z-10 rounded bg-ink/80 px-2 py-0.5 text-[10px] font-medium tracking-wide text-white uppercase">{badge}</span>}
        <div
          role="group"
          aria-roledescription="image viewer"
          aria-label={alt}
          aria-describedby={helpId}
          aria-keyshortcuts="+ - R 0 ArrowUp ArrowDown ArrowLeft ArrowRight"
          tabIndex={0}
          className="relative max-w-full cursor-grab touch-none select-none active:cursor-grabbing focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
          style={{ transform: `translate(${offset.x}px, ${offset.y}px) scale(${zoom}) rotate(${rotation}deg)`, transition: drag.current ? 'none' : 'transform 200ms' }}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
          onKeyDown={(event) => {
            if (event.key === '+' || event.key === '=') setZoom((z) => Math.min(z * 1.25, 5))
            else if (event.key === '-') setZoom((z) => Math.max(z / 1.25, 1))
            else if (event.key === 'r' || event.key === 'R') setRotation((r) => (r + 90) % 360)
            else if (event.key === '0') reset()
            else if (zoom > 1 && event.key.startsWith('Arrow')) {
              event.preventDefault()
              const step = 20
              setOffset((o) => ({ x: o.x + (event.key === 'ArrowLeft' ? -step : event.key === 'ArrowRight' ? step : 0), y: o.y + (event.key === 'ArrowUp' ? -step : event.key === 'ArrowDown' ? step : 0) }))
            }
          }}
        >
          <img src={src} alt="" onError={onImageError} className="block max-h-[420px] max-w-full" draggable={false} />
          {overlays && <div className="pointer-events-none absolute inset-0">{overlays}</div>}
        </div>
      </div>
      <p id={helpId} className="sr-only">{t.evidenceUx.viewerHelp}</p>
      <div className="flex items-center justify-between border-t px-3 py-1.5 text-xs" role="toolbar" aria-label={t.evidence.viewer}>
        <span role="status" className="font-mono text-muted-foreground">{t.evidenceUx.viewerState(Math.round(zoom * 100), rotation)}</span>
        <span className="flex items-center gap-1">
          <Button variant="ghost" size="sm" aria-label={`${t.evidence.zoom} +`} onClick={() => setZoom((z) => Math.min(z * 1.25, 5))}><ZoomIn aria-hidden="true" className="size-4" /></Button>
          <Button variant="ghost" size="sm" aria-label={`${t.evidence.zoom} −`} disabled={zoom === 1} onClick={() => setZoom((z) => Math.max(z / 1.25, 1))}><ZoomOut aria-hidden="true" className="size-4" /></Button>
          <Button variant="ghost" size="sm" aria-label={t.evidence.rotate} onClick={() => setRotation((r) => (r + 90) % 360)}><RotateCw aria-hidden="true" className="size-4" /></Button>
          <Button variant="ghost" size="sm" aria-label={t.evidence.reset} disabled={zoom === 1 && rotation === 0 && offset.x === 0 && offset.y === 0} onClick={reset}><Undo2 aria-hidden="true" className="size-4" /></Button>
        </span>
      </div>
    </div>
  )
}
