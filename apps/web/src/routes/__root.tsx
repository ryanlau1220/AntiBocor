import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createRootRoute, HeadContent, Link, Outlet, Scripts } from '@tanstack/react-router'
import { useState } from 'react'
import { UncertainIcon } from '@/components/icons'
import { EmptyState } from '@/components/page'
import { ScenarioSwitcher } from '@/components/scenario-switcher'
import { AppShell } from '@/components/shell'
import { Button } from '@/components/ui/button'
import { Toaster } from '@/components/ui/sonner'
import { TooltipProvider } from '@/components/ui/tooltip'
import { LocaleProvider, useT } from '@/lib/i18n'
import '../style.css'
export const Route = createRootRoute({
  head: () => ({ meta: [{ charSet: 'utf-8' }, { name: 'viewport', content: 'width=device-width, initial-scale=1' }, { title: 'AntiBocor: Examination resilience' }], links: [{ rel: 'icon', type: 'image/svg+xml', href: '/favicon.svg' }, { rel: 'apple-touch-icon', href: '/apple-touch-icon.png' }] }),
  component: Root,
  notFoundComponent: NotFound,
})
function Root() {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false } } }))
  return (
    <html lang="en">
      <head><HeadContent /></head>
      <body>
        <QueryClientProvider client={client}>
          <LocaleProvider>
            <TooltipProvider delayDuration={200}>
              <AppShell scenarioSlot={<ScenarioSwitcher />}><Outlet /></AppShell>
              <Toaster position="bottom-right" />
            </TooltipProvider>
          </LocaleProvider>
        </QueryClientProvider>
        <Scripts />
      </body>
    </html>
  )
}
function NotFound() {
  const t = useT()
  return <EmptyState icon={UncertainIcon} title={t.states.notFound} action={<Button asChild variant="outline"><Link to="/">{t.states.backToControlRoom}</Link></Button>} />
}
