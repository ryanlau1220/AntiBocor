import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'
/** The one question the current stage asks, with its primary action. */
export function StagePanel({ eyebrow, title, line, tone = 'neutral', children }: { eyebrow?: string; title: string; line?: ReactNode; tone?: 'neutral' | 'uncertain' | 'verified'; children?: ReactNode }) {
  return <section className={cn('space-y-3 border p-4', tone === 'uncertain' && 'border-uncertain bg-uncertain-soft', tone === 'verified' && 'border-verified bg-verified-soft', tone === 'neutral' && 'bg-sheet')}>
    {eyebrow && <p className="eyebrow">{eyebrow}</p>}
    <h2 className={cn('font-display text-2xl leading-tight', tone === 'verified' && 'text-verified')}>{title}</h2>
    {line && <div className="text-sm text-ink-soft">{line}</div>}
    {children}
  </section>
}
