import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { RefusalIcon } from '@/components/icons'
import { DocumentSheet, Rule, StatusStamp } from '@/components/paper'
import { Button } from '@/components/ui/button'
import { useT } from '@/lib/i18n'

export function PageTitle({ title, actions, icon: Icon }: { title: ReactNode; actions?: ReactNode; icon?: LucideIcon }) {
  return (
    <div className="mb-8">
      <div className="flex flex-wrap items-end justify-between gap-6 pb-4">
        <h1 className="flex max-w-3xl items-center gap-3 text-title-1 font-medium text-ink">{Icon && <Icon aria-hidden="true" className="size-6 shrink-0" />}{title}</h1>
        {actions}
      </div>
      <Rule />
    </div>
  )
}

export function Loading() {
  const t = useT()
  return <div role="status" aria-live="polite" className="grid h-64 place-items-center"><p className="eyebrow animate-pulse">{t.states.loading}</p></div>
}

export function EmptyState({ title, children, action, icon: Icon }: { title: ReactNode; children?: ReactNode; action?: ReactNode; icon?: LucideIcon }) {
  return (
    <DocumentSheet as="div" className="grid place-items-center gap-3 p-8 text-center">
      {Icon && <Icon aria-hidden="true" className="size-8 text-ink-soft" />}
      <p className="font-display text-title-2 text-ink-soft">{title}</p>
      {children && <div className="max-w-prose text-sm text-ink-soft">{children}</div>}
      {action}
    </DocumentSheet>
  )
}

export function ErrorState({ title, detail, onRetry }: { title: ReactNode; detail?: ReactNode; onRetry?: () => void }) {
  const t = useT()
  return (
    <div role="alert" className="mx-auto max-w-lg">
      <DocumentSheet as="div" className="grid place-items-center gap-3 p-8 text-center">
        <StatusStamp tone="compromise" icon={RefusalIcon}>{t.states.error}</StatusStamp>
        <p className="font-display text-title-2 text-ink">{title}</p>
        {detail && <p className="text-sm text-ink-soft">{detail}</p>}
        {onRetry && <Button className="mt-1" onClick={onRetry}>{t.states.retry}</Button>}
      </DocumentSheet>
    </div>
  )
}
