import type { ReactNode } from 'react'

export function PageTitle({ eyebrow, title, children, actions }: { eyebrow: string; title: ReactNode; children?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-6">
      <div className="max-w-3xl">
        <p className="eyebrow mb-2">{eyebrow}</p>
        <h1 className="text-4xl leading-[1.05] font-medium text-ink md:text-5xl">{title}</h1>
        {children && <div className="mt-3 text-[15px] leading-relaxed text-ink-soft">{children}</div>}
      </div>
      {actions}
    </div>
  )
}

export function Loading() {
  return <div className="grid h-64 place-items-center"><p className="eyebrow animate-pulse">Loading scenario</p></div>
}
