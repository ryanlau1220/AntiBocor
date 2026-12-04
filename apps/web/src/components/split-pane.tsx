import type { ReactNode } from 'react'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useMediaQuery } from '@/lib/use-media-query'
import { cn } from '@/lib/utils'

type Pane = { id: string; title: string; content: ReactNode; className?: string }

/** Side-by-side panes on wide screens; below the breakpoint the same panes become tabs. Each pane mounts once, in whichever layout is active. */
export function SplitPane({ label, panes, columns, collapseBelow = 1024 }: { label: string; panes: Pane[]; columns: string; collapseBelow?: number }) {
  const wide = useMediaQuery(`(min-width: ${collapseBelow}px)`, true)
  if (wide) {
    return (
      <div className="grid divide-x" style={{ gridTemplateColumns: columns }}>
        {panes.map((pane) => <div key={pane.id} className={cn('min-w-0 px-6 first:pl-0 last:pr-0', pane.className)}>{pane.content}</div>)}
      </div>
    )
  }
  return (
    <Tabs defaultValue={panes[0]?.id}>
      <TabsList aria-label={label} className="w-full justify-start overflow-x-auto">
        {panes.map((pane) => <TabsTrigger key={pane.id} value={pane.id}>{pane.title}</TabsTrigger>)}
      </TabsList>
      {panes.map((pane) => (
        <TabsContent key={pane.id} value={pane.id} forceMount className={cn('min-w-0 data-[state=inactive]:hidden', pane.className)}>{pane.content}</TabsContent>
      ))}
    </Tabs>
  )
}
