import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { createRootRoute, HeadContent, Link, Outlet, Scripts, useRouterState } from '@tanstack/react-router'
import { FileSearch, Layers3, PenLine, RotateCcw, ShieldCheck, Workflow } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { Toaster } from '@/components/ui/sonner'
import { TooltipProvider } from '@/components/ui/tooltip'
import { latestFamilies, useAction, useScenario, type Scenario } from '@/lib/api'
import { cn } from '@/lib/utils'
import '../style.css'

export const Route = createRootRoute({
  head: () => ({ meta: [{ charSet: 'utf-8' }, { name: 'viewport', content: 'width=device-width, initial-scale=1' }, { title: 'AntiBocor · Examination resilience' }] }),
  component: Root,
  notFoundComponent: () => <p className="p-10 font-display text-2xl">This page does not exist.</p>,
})

function Root() {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false } } }))
  return (
    <html lang="en">
      <head><HeadContent /></head>
      <body>
        <QueryClientProvider client={client}>
          <TooltipProvider delayDuration={200}>
            <Shell><Outlet /></Shell>
            <Toaster position="bottom-right" richColors />
          </TooltipProvider>
        </QueryClientProvider>
        <Scripts />
      </body>
    </html>
  )
}

const stages = [
  { to: '/studio', label: 'Author', icon: PenLine, status: (s: Scenario) => `${latestFamilies(s).filter((f) => f.approval_status === 'approved').length} approved families` },
  { to: '/compile', label: 'Compile', icon: Layers3, status: (s: Scenario) => (!s.compilation ? 'not compiled' : s.compilation.mode === 'shared' ? 'shared-paper baseline' : `${s.compilation.forms.length} isolated papers`) },
  { to: '/forensics', label: 'Detect', icon: FileSearch, status: (s: Scenario) => { const open = s.incidents.filter((i) => i.status === 'uploaded' || i.status === 'investigating').length; return open ? `${open} under review` : `${s.incidents.length} report${s.incidents.length === 1 ? '' : 's'}` } },
  { to: '/recovery', label: 'Recover', icon: Workflow, status: (s: Scenario) => { const pending = s.incidents.filter((i) => i.status === 'confirmed' || i.status === 'planned').length; return pending ? `${pending} awaiting decision` : `${s.incidents.filter((i) => i.status === 'resolved').length} resolved` } },
] as const

type Health = { ollama: { reachable: boolean; models: Record<string, { name: string; available: boolean }> } }

function ModelStatus() {
  const health = useQuery({ queryKey: ['health'], queryFn: () => fetch('/api/health').then((r) => r.json() as Promise<Health>), refetchInterval: 30000 })
  if (!health.data) return null
  const models = Object.values(health.data.ollama.models)
  const ready = health.data.ollama.reachable && models.every((m) => m.available)
  return (
    <span className="hidden items-center gap-1.5 text-[11px] text-muted-foreground md:flex" title={models.map((m) => `${m.name}: ${m.available ? 'ready' : 'missing'}`).join('\n')}>
      <span className={cn('size-2 rounded-full', ready ? 'bg-verdigris' : 'bg-oxblood')} />
      {ready ? `Local AI ready · ${models.map((m) => m.name).join(' + ')}` : 'Local AI unavailable'}
    </span>
  )
}

function Shell({ children }: { children: ReactNode }) {
  const scenario = useScenario()
  const path = useRouterState({ select: (s) => s.location.pathname })
  const reset = useAction('Synthetic scenario reset')
  const sitting = scenario.data?.compilation?.blueprint.sitting
  const days = sitting ? Math.ceil((new Date(sitting.starts_at).getTime() - Date.now()) / 86400000) : null
  return (
    <div className="min-h-screen">
      <header className="border-b bg-paper/80 backdrop-blur">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-x-8 gap-y-3 px-6 py-4">
          <Link to="/" className="group flex items-center gap-3">
            <span className="grid size-10 place-items-center rounded-full border-2 border-intaglio text-intaglio transition-transform group-hover:rotate-12"><ShieldCheck className="size-5" /></span>
            <span>
              <span className="block font-display text-2xl leading-none font-semibold tracking-tight text-ink">AntiBocor</span>
              <span className="text-[11px] text-muted-foreground">Protect the paper. Protect the future.</span>
            </span>
          </Link>
          <nav aria-label="Workflow" className="order-3 flex w-full items-stretch gap-1 overflow-x-auto lg:order-none lg:w-auto lg:flex-1">
            {stages.map((stage, index) => {
              const active = path.startsWith(stage.to)
              return (
                <Link key={stage.to} to={stage.to} className={cn('group flex min-w-[150px] flex-1 items-center gap-3 rounded-md border border-transparent px-3 py-2 transition-colors hover:border-border hover:bg-card', active && 'border-border bg-card shadow-sm')}>
                  <span className={cn('grid size-7 shrink-0 place-items-center rounded-full border font-mono text-[11px]', active ? 'border-intaglio bg-intaglio text-primary-foreground' : 'text-ink-soft')}>{index + 1}</span>
                  <span className="min-w-0">
                    <span className="flex items-center gap-1.5 text-sm font-semibold text-ink"><stage.icon className="size-3.5" />{stage.label}</span>
                    <span className="block truncate text-[11px] text-muted-foreground">{scenario.data ? stage.status(scenario.data) : '…'}</span>
                  </span>
                </Link>
              )
            })}
          </nav>
          <div className="ml-auto flex items-center gap-4">
            <ModelStatus />
            {sitting && days !== null && (
              <div className="text-right">
                <p className="font-mono text-[11px] text-ink">Original · {sitting.paper_code}</p>
                <p className="text-[11px] text-muted-foreground">{days > 0 ? `original sits in ${days} days` : 'original sitting date passed'}</p>
              </div>
            )}
            <Button variant="outline" size="sm" disabled={reset.isPending} onClick={() => { if (window.confirm('Reset the synthetic scenario and its history?')) reset.mutate({ path: '/reset' }) }}>
              <RotateCcw /> Reset
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1440px] px-6 pt-8 pb-16">
        {scenario.isError ? (
          <div className="mx-auto max-w-lg rounded-lg border bg-card p-8 text-center">
            <p className="font-display text-2xl">The local API is not reachable.</p>
            <p className="mt-2 text-sm text-muted-foreground">Start the API on 127.0.0.1:8000, then try again.</p>
            <Button className="mt-4" onClick={() => void scenario.refetch()}>Try again</Button>
          </div>
        ) : children}
      </main>
      <footer className="border-t py-5 text-center text-[11px] text-muted-foreground">Synthetic demonstration · no real papers, candidates or authenticated examiners · local inference only</footer>
    </div>
  )
}
