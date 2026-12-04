import type { ReactNode } from 'react'

export function PageTitle({ title, actions }: { title: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-6">
      <div className="max-w-3xl">
        <h1 className="text-4xl leading-[1.05] font-medium text-ink md:text-5xl">{title}</h1>
      </div>
      {actions}
    </div>
  )
}

export function Loading() {
  return <div className="grid h-64 place-items-center"><p className="eyebrow animate-pulse">Loading scenario</p></div>
}
