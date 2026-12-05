import { useQuery } from '@tanstack/react-query'
import { Link, useLinkProps, useRouterState } from '@tanstack/react-router'
import { ChevronRight } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { LocalAiStatus } from '@/components/local-ai'
import { ErrorState } from '@/components/page'
import { LanguageIcon, ModelOffIcon, PaperIcon, ResetIcon, ResitIcon, stageIcons } from '@/components/icons'
import { Meta, StatusStamp } from '@/components/paper'
import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog'
import { totalCandidates, useAction, useScenario, type Scenario } from '@/lib/api'
import { useLocale, useT, type Messages } from '@/lib/i18n'
import { cn } from '@/lib/utils'
import { useUnsavedEvidence } from '@/lib/unsaved-evidence'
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
        <div className="mx-auto grid w-full max-w-[1600px] grid-cols-[auto_minmax(0,1fr)] items-center gap-x-6 gap-y-3 px-4 py-4 sm:px-6 lg:grid-cols-[auto_1fr_auto] lg:px-8">
          <Wordmark />
          <div className="col-span-full row-start-2 flex min-w-0 flex-wrap items-center gap-x-6 gap-y-2 lg:col-span-1 lg:col-start-2 lg:row-start-1">
            {sittingSlot ?? <SittingFolio scenario={scenario.data} />}
            {scenarioSlot ?? <ScenarioContext scenario={scenario.data} />}
            <ModelReadiness />
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2 sm:gap-4">
            <LanguageSwitch />
            <ResetScenario />
          </div>
        </div>
        <StageNav scenario={scenario.data} />
      </header>
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1600px] flex-1 px-4 pt-6 pb-16 focus:outline-none sm:px-6 lg:px-8">
        {scenario.isError ? <ErrorState title={t.states.apiDown} detail={t.states.apiDownDetail} onRetry={() => void scenario.refetch()} /> : children}
      </main>
      <footer className="border-t py-6 text-xs text-ink-soft">
        <div className="mx-auto w-full max-w-[1600px] px-4 sm:px-6 lg:px-8"><Meta className="gap-x-4">{t.footer.map((part) => <span key={part}>{part}</span>)}</Meta></div>
      </footer>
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
    <a {...link} aria-label="AntiBocor" className="block w-36 shrink-0 rounded-sm sm:w-40">
      <img src="/logo.png" alt="" className="block h-auto w-full" />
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
    <p className="flex min-w-0 items-center gap-2 truncate font-mono text-xs text-ink">
      <PaperIcon aria-hidden="true" className="size-3.5 shrink-0" />{sitting.paper_code}
      <ResitIcon aria-hidden="true" className="size-3.5 shrink-0 text-ink-soft" /><span className="text-ink-soft">{starts} MYT</span>
    </p>
  )
}
function ScenarioContext({ scenario }: { scenario?: Scenario }) {
  const t = useT()
  if (!scenario) return null
  return (
    <span className="flex min-w-0 items-center gap-2">
      <span className="truncate text-xs text-ink-soft tabular-nums">{t.scenario.candidates(totalCandidates(scenario))}</span>
    </span>
  )
}
type Health = { ollama: { reachable: boolean; models: Record<string, { name: string; available: boolean }> } }
/** Shown only when something needs attention: local AI trouble or a configured server model that is unavailable. */
function ModelReadiness() {
  const t = useT()
  const health = useQuery({ queryKey: ['health'], queryFn: () => fetch('/api/health').then((r) => r.json() as Promise<Health>), refetchInterval: 30000 })
  const models = Object.values(health.data?.ollama.models ?? {})
  const serverUnavailable = models.length > 0 && !(health.data?.ollama.reachable && models.every((m) => m.available))
  return (
    <span className="flex min-w-0 items-center gap-3">
      <LocalAiStatus />
      {serverUnavailable && <StatusStamp tone="uncertain" icon={ModelOffIcon}>{t.ai.serverModelUnavailable}</StatusStamp>}
    </span>
  )
}
function LanguageSwitch() {
  const t = useT()
  const { locale, setLocale } = useLocale()
  return (
    <div role="group" aria-label={t.language.label} className="flex items-center rounded-md border border-control p-1">
      <LanguageIcon aria-hidden="true" className="mx-1.5 size-4 text-ink-soft" />
      <Button size="sm" variant={locale === 'en' ? 'default' : 'ghost'} aria-pressed={locale === 'en'} lang="en" onClick={() => setLocale('en')}>EN</Button>
      <Button size="sm" variant={locale === 'ms' ? 'default' : 'ghost'} aria-pressed={locale === 'ms'} lang="ms" onClick={() => setLocale('ms')}>BM</Button>
    </div>
  )
}
function ResetScenario() {
  const t = useT()
  const unsavedEvidence = useUnsavedEvidence()
  const scenario = useScenario()
  const [open, setOpen] = useState(false)
  const reset = useAction(t.reset.done)
  return (
    <Dialog open={open} onOpenChange={(next) => { if (!reset.isPending) setOpen(next) }}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" title={unsavedEvidence ? t.evidenceUx.finishFirst : undefined} disabled={reset.isPending || unsavedEvidence}><ResetIcon aria-hidden="true" />{t.reset.open}</Button>
      </DialogTrigger>
      <DialogContent showCloseButton={false}>
        <DialogHeader>
          <DialogTitle className="font-display text-title-3 font-medium text-ink">{t.reset.title}</DialogTitle>
          <DialogDescription>{t.reset.description(scenario.data?.scenario.name ?? '')}</DialogDescription>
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
  { to: '/studio', icon: stageIcons.author, label: (t: Messages) => t.nav.author, status: () => null },
  { to: '/compile', icon: stageIcons.compile, label: (t: Messages) => t.nav.compile, status: (s: Scenario, t: Messages) => (!s.compilation ? t.stage.notCompiled : s.compilation.mode === 'shared' ? t.stage.sharedBaseline : null) },
  { to: '/forensics', icon: stageIcons.detect, label: (t: Messages) => t.nav.detect, status: (s: Scenario, t: Messages) => { const open = s.incidents.filter((i) => i.status === 'uploaded' || i.status === 'investigating').length; return open ? t.stage.underReview(open) : null } },
  { to: '/recovery', icon: stageIcons.recover, label: (t: Messages) => t.nav.recover, status: (s: Scenario, t: Messages) => { const pending = s.incidents.filter((i) => i.status === 'confirmed' || i.status === 'planned').length; return pending ? t.stage.awaitingDecision(pending) : null } },
] as const
const navLink = 'flex h-14 min-w-0 items-center justify-center gap-2 border-b-2 border-transparent px-2 text-sm lg:px-3 text-ink-soft transition-colors hover:text-ink sm:justify-start aria-[current=page]:border-ink aria-[current=page]:font-semibold aria-[current=page]:text-ink'
function StageNav({ scenario }: { scenario?: Scenario }) {
  const t = useT()
  return (
    <nav aria-label={t.nav.label}>
      <ol className="mx-auto grid w-full max-w-[1600px] grid-cols-3 px-4 sm:flex sm:items-center sm:gap-1 sm:px-6 lg:gap-2 lg:px-8">
        <li className="flex min-w-0">
          <Link to="/" activeOptions={{ exact: true }} className={navLink}>{t.nav.controlRoom}</Link>
        </li>
        <li className="flex min-w-0">
          <Link to="/network" className={navLink}>{t.nav.network}</Link>
        </li>
        <li aria-hidden="true" className="mx-2 hidden h-6 w-px bg-rule sm:block" />
        {stages.map((stage, index) => (
          <li key={stage.to} className="flex min-w-0 items-center gap-2">
            {index > 0 && <ChevronRight aria-hidden="true" className="hidden size-4 shrink-0 text-ink-soft lg:block" />}
            <Link to={stage.to} activeOptions={{ includeSearch: false }} className={navLink}>
              <stage.icon aria-hidden="true" className="size-4 shrink-0" /><span className="font-mono text-xs">{index + 1}</span><span className="truncate">{stage.label(t)}</span>
              {scenario && stage.status(scenario, t) && <span className="hidden min-w-0 truncate text-xs font-normal text-ink-soft xl:block">{stage.status(scenario, t)}</span>}
            </Link>
          </li>
        ))}
      </ol>
    </nav>
  )
}
