import type { LucideIcon } from 'lucide-react'
import { Minus, X } from 'lucide-react'
import { ApprovalIcon, LeakIcon, UncertainIcon } from '@/components/icons'
import { Children, Fragment, useId, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { Table } from '@/components/ui/table'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'

/** A paper sheet on the canvas. A title, folio or actions add a header row above a hairline. */
export function DocumentSheet({ title, folio, actions, as: Element = 'section', className, children }: { title?: ReactNode; folio?: ReactNode; actions?: ReactNode; as?: 'section' | 'article' | 'div'; className?: string; children: ReactNode }) {
  const headingId = useId()
  const header = title !== undefined || folio !== undefined || actions !== undefined
  return (
    <Element aria-labelledby={title !== undefined ? headingId : undefined} className={cn('paper-sheet', className)}>
      {header && (
        <>
          <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2 px-5 pt-4 pb-3">
            {title !== undefined && <h2 id={headingId} className="font-display text-title-3 font-medium text-ink">{title}</h2>}
            {(folio !== undefined || actions) && <div className="ml-auto flex items-center gap-3">{folio !== undefined && <Folio>{folio}</Folio>}{actions}</div>}
          </header>
          <Rule />
        </>
      )}
      {children}
    </Element>
  )
}

/** Details for the current selection, beside the sheet on wide screens and below it otherwise. */
export function InspectorPanel({ title, children, onClose }: { title: string; children: ReactNode; onClose?: () => void }) {
  const t = useT()
  return (
    <aside aria-label={title} className="border-t bg-sheet lg:border-t-0 lg:border-l">
      <div className="flex items-center justify-between gap-3 px-5 pt-4 pb-3">
        <h2 className="font-display text-title-3 font-medium text-ink">{title}</h2>
        {onClose && <Button variant="ghost" size="icon-sm" aria-label={t.states.close} onClick={onClose}><X aria-hidden="true" /></Button>}
      </div>
      <Rule />
      <div className="px-5 py-4">{children}</div>
    </aside>
  )
}

const stampTones = {
  verified: 'border-verified text-verified',
  compromise: 'border-compromise text-compromise',
  uncertain: 'border-dashed border-uncertain text-uncertain',
  neutral: 'border-control text-ink-soft',
}
const stampIcons: Partial<Record<keyof typeof stampTones, LucideIcon>> = { verified: ApprovalIcon, compromise: LeakIcon, uncertain: UncertainIcon }

/** An empty value cell. */
export function Empty() {
  const t = useT()
  return <><Minus aria-hidden="true" className="inline size-3 text-muted-foreground" /><span className="sr-only">{t.states.none}</span></>
}
/** A status that always carries visible text, so colour is never the only signal. Uncertain is dashed. */
export function StatusStamp({ tone, icon, className, children }: { tone: keyof typeof stampTones; icon?: LucideIcon; className?: string; children: ReactNode }) {
  const Icon = icon ?? stampIcons[tone]
  return (
    <span className={cn('stamp', stampTones[tone], className)}>
      {Icon && <Icon aria-hidden="true" className="size-3" />}
      {children}
    </span>
  )
}

/** Inline facts set apart by a hairline divider instead of a punctuation mark. Falsy children are skipped. */
export function Meta({ className, children }: { className?: string; children: ReactNode }) {
  const items = Children.toArray(children)
  return (
    <span className={cn('inline-flex flex-wrap items-center gap-x-2 gap-y-0.5', className)}>
      {items.map((item, index) => <Fragment key={index}>{index > 0 && <> <span aria-hidden="true" className="h-3 w-px shrink-0 bg-rule" /> </>}{item}</Fragment>)}
    </span>
  )
}
export function Folio({ children }: { children: ReactNode }) {
  return <Meta className="font-mono text-[11px] tabular-nums text-ink-soft">{children}</Meta>
}

export function Rule({ variant = 'hair' }: { variant?: 'hair' | 'double' }) {
  return <hr className={variant === 'double' ? 'rule-double' : 'rule-hair'} />
}

/** A table that scrolls inside its own labelled, focusable region instead of widening the page. */
export function DataTable({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className="overflow-x-auto tabular-nums [&>[data-slot=table-container]]:overflow-visible">
      <Table className={className}>{children}</Table>
    </div>
  )
}
