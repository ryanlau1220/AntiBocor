import { useQuery } from '@tanstack/react-query'
import { Link, useLinkProps, useRouterState } from '@tanstack/react-router'
import { CircleAlert, CircleCheck, RotateCcw } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ErrorState } from '@/components/page'
import { StatusStamp } from '@/components/paper'
import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog'
import { latestFamilies, totalCandidates, useAction, useScenario, type Scenario } from '@/lib/api'
import { useLocale, useT, type Messages } from '@/lib/i18n'
/** The masthead, stage navigation and footer around every page. The sitting and scenario slots default to read-only context from the scenario. */
export function AppShell({ children, sittingSlot, scenarioSlot }: { children: ReactNode; sittingSlot?: ReactNode; scenarioSlot?: ReactNode }) {
  const t = useT()
  const scenario = useScenario()
  useFocusMainOnNavigation()
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-sm focus:bg-sheet focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:text-ink focus:ring-2 focus:ring-ink">
        {t.skipToContent}
      </a>
      <header className="border-b bg-canvas">
        <div className="mx-auto flex w-full max-w-[1600px] flex-wrap items-center gap-x-6 gap-y-3 px-4 py-3 sm:px-6 lg:px-8">
          <Wordmark />
          <div className="order-3 flex min-w-0 basis-full flex-wrap items-center gap-x-5 gap-y-2 lg:order-none lg:basis-auto lg:flex-1">
            {sittingSlot ?? <SittingFolio scenario={scenario.data} />}
            {scenarioSlot ?? <ScenarioContext scenario={scenario.data} />}
            <ModelReadiness />
          </div>
          <div className="ml-auto flex items-center gap-3">
            <LanguageSwitch />
            <ResetScenario />
          </div>
        </div>
        <StageNav scenario={scenario.data} />
      </header>
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1600px] flex-1 px-4 pt-6 pb-16 focus:outline-none sm:px-6 lg:px-8">
        {scenario.isError ? <ErrorState title={t.states.apiDown} detail={t.states.apiDownDetail} onRetry={() => void scenario.refetch()} /> : children}
      </main>
      <footer className="border-t px-4 py-5 text-center text-[11px] text-ink-soft">{t.footer}</footer>
    </div>
  )
}
/** After a route change, move focus to the page content so keyboard and screen-reader users start there. */
function useFocusMainOnNavigation() {
  const pathname = useRouterState({ select: (s) => s.location.pathname })
  const previous = useRef(pathname)
  useEffect(() => {
    if (previous.current === pathname) return
    previous.current = pathname
    document.getElementById('main')?.focus({ preventScroll: true })
  }, [pathname])
}
/** A home link that never reports itself as the current page; the stage nav's Control room link does that. */
function Wordmark() {
  const { 'aria-current': _current, ...link } = useLinkProps({ to: '/' })
  return (
    <a {...link} className="flex items-center gap-2.5 rounded-sm">
      <span aria-hidden="true" className="relative block h-5 w-4">
        <span className="absolute inset-0 translate-x-1 translate-y-1 rounded-[1px] border border-ink bg-sheet" />
        <span className="absolute inset-0 rounded-[1px] border border-ink bg-sheet" />
      </span>
      <span className="font-display text-2xl leading-none font-semibold tracking-tight text-ink">AntiBocor</span>
    </a>
  )
}
function SittingFolio({ scenario }: { scenario?: Scenario }) {
  const t = useT()
  const { locale } = useLocale()
  if (!scenario) return null
  const sitting = scenario.compilation?.blueprint.sitting
  if (!sitting) return <span className="text-xs text-ink-soft">{t.sitting.none}</span>
  const starts = new Intl.DateTimeFormat(locale === 'ms' ? 'ms-MY' : 'en-MY', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kuala_Lumpur' }).format(new Date(sitting.starts_at))
  return (
    <p className="min-w-0 truncate font-mono text-[11px] text-ink">
      {t.sitting.original} · {sitting.paper_code} <span className="text-ink-soft">· {starts} MYT</span>
    </p>
  )
}
function ScenarioContext({ scenario }: { scenario?: Scenario }) {
  const t = useT()
  if (!scenario) return null
  return (
    <span className="flex min-w-0 items-center gap-2">
      <StatusStamp tone="neutral">{t.scenario.synthetic}</StatusStamp>
      <span className="truncate text-xs text-ink-soft tabular-nums">{t.scenario.candidates(totalCandidates(scenario))}</span>
    </span>
  )
}
type Health = { ollama: { reachable: boolean; models: Record<string, { name: string; available: boolean }> } }
function ModelReadiness() {
  const t = useT()
  const health = useQuery({ queryKey: ['health'], queryFn: () => fetch('/api/health').then((r) => r.json() as Promise<Health>), refetchInterval: 30000 })
  if (!health.data) {
    return health.isError
      ? <StatusStamp tone="compromise" icon={CircleAlert}>{t.ai.unavailable}</StatusStamp>
      : <StatusStamp tone="neutral">{t.ai.checking}</StatusStamp>
  }
  const models = Object.values(health.data.ollama.models)
  const ready = health.data.ollama.reachable && models.every((m) => m.available)
  return (
    <span className="flex min-w-0 items-center gap-2">
      {ready
        ? <StatusStamp tone="verified" icon={CircleCheck}>{t.ai.ready}</StatusStamp>
        : <StatusStamp tone="compromise" icon={CircleAlert}>{t.ai.unavailable}</StatusStamp>}
      <span aria-hidden="true" className="hidden truncate font-mono text-[11px] text-ink-soft xl:inline">{models.map((m) => m.name).join(' + ')}</span>
      <span className="sr-only">{models.map((m) => `${m.name}: ${m.available ? t.ai.modelReady : t.ai.modelMissing}`).join(', ')}</span>
    </span>
  )
}
function LanguageSwitch() {
  const t = useT()
  const { locale, setLocale } = useLocale()
  return (
    <div role="group" aria-label={t.language.label} className="flex rounded-md border border-control p-0.5">
      <Button size="sm" variant={locale === 'en' ? 'default' : 'ghost'} aria-pressed={locale === 'en'} lang="en" onClick={() => setLocale('en')}>EN</Button>
      <Button size="sm" variant={locale === 'ms' ? 'default' : 'ghost'} aria-pressed={locale === 'ms'} lang="ms" onClick={() => setLocale('ms')}>BM</Button>
    </div>
  )
}
function ResetScenario() {
  const t = useT()
  const scenario = useScenario()
  const [open, setOpen] = useState(false)
  const reset = useAction(t.reset.done)
  return (
    <Dialog open={open} onOpenChange={(next) => { if (!reset.isPending) setOpen(next) }}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" disabled={reset.isPending}><RotateCcw aria-hidden="true" />{t.reset.open}</Button>
      </DialogTrigger>
      <DialogContent showCloseButton={false}>
        <DialogHeader>
          <DialogTitle className="font-display text-title-3 font-medium text-ink">{t.reset.title}</DialogTitle>
          <DialogDescription>{t.reset.description(scenario.data?.scenario.name ?? t.scenario.synthetic)}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          {/* Cancel comes first, so the dialog opens with focus on the safe choice. */}
          <DialogClose asChild><Button variant="outline">{t.reset.cancel}</Button></DialogClose>
          <Button variant="destructive" disabled={reset.isPending} onClick={() => reset.mutate({ path: '/reset' }, { onSuccess: () => setOpen(false) })}>{t.reset.confirm}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
const stages = [
  { to: '/studio', label: (t: Messages) => t.nav.author, status: (s: Scenario, t: Messages) => t.stage.approvedFamilies(latestFamilies(s).filter((f) => f.approval_status === 'approved').length) },
  { to: '/compile', label: (t: Messages) => t.nav.compile, status: (s: Scenario, t: Messages) => (!s.compilation ? t.stage.notCompiled : s.compilation.mode === 'shared' ? t.stage.sharedBaseline : t.stage.isolatedPapers(s.compilation.forms.length)) },
  { to: '/forensics', label: (t: Messages) => t.nav.detect, status: (s: Scenario, t: Messages) => { const open = s.incidents.filter((i) => i.status === 'uploaded' || i.status === 'investigating').length; return open ? t.stage.underReview(open) : t.stage.reports(s.incidents.length) } },
  { to: '/recovery', label: (t: Messages) => t.nav.recover, status: (s: Scenario, t: Messages) => { const pending = s.incidents.filter((i) => i.status === 'confirmed' || i.status === 'planned').length; return pending ? t.stage.awaitingDecision(pending) : t.stage.resolved(s.incidents.filter((i) => i.status === 'resolved').length) } },
] as const
const navLink = 'flex min-w-0 flex-1 flex-col items-center gap-0.5 border-b-2 border-transparent px-1 py-2.5 text-center text-xs text-ink-soft transition-colors hover:text-ink sm:items-start sm:px-3 sm:text-left sm:text-sm aria-[current=page]:border-ink aria-[current=page]:font-semibold aria-[current=page]:text-ink'
function StageNav({ scenario }: { scenario?: Scenario }) {
  const t = useT()
  return (
    <nav aria-label={t.nav.label}>
      <ol className="mx-auto grid w-full max-w-[1600px] grid-cols-3 px-4 sm:flex sm:px-6 lg:px-8">
        <li className="flex min-w-0 sm:mr-4">
          <Link to="/" activeOptions={{ exact: true }} className={navLink}>{t.nav.controlRoom}</Link>
        </li>
        <li className="flex min-w-0 sm:mr-4">
          <Link to="/network" className={navLink}>{t.nav.network}</Link>
        </li>
        {stages.map((stage, index) => (
          <li key={stage.to} className="flex min-w-0 items-center sm:flex-1">
            {index > 0 && <span aria-hidden="true" className="hidden px-1 text-ink-soft sm:block">→</span>}
            <Link to={stage.to} activeOptions={{ includeSearch: false }} className={navLink}>
              <span className="flex items-baseline gap-1.5"><span className="font-mono text-[11px]">{index + 1}</span>{stage.label(t)}</span>
              <span className="hidden max-w-full truncate text-[11px] font-normal text-ink-soft lg:block">{scenario ? stage.status(scenario, t) : '…'}</span>
            </Link>
          </li>
        ))}
      </ol>
    </nav>
  )
}
