import type { CSSProperties, ReactNode } from 'react'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { cn } from '@/lib/utils'
type Pane = { id: string; title: string; content: ReactNode; className?: string }
/** Side-by-side panes from the lg breakpoint (1024 px); below it the same panes become tabs. One tree serves both layouts, so crossing the breakpoint keeps pane state. */
export function SplitPane({ label, panes, columns }: { label: string; panes: Pane[]; columns: string }) {
  return (
    <Tabs defaultValue={panes[0]?.id}>
      <TabsList aria-label={label} className="w-full justify-start overflow-x-auto lg:hidden">
        {panes.map((pane) => <TabsTrigger key={pane.id} value={pane.id}>{pane.title}</TabsTrigger>)}
      </TabsList>
      <div className="lg:grid lg:grid-cols-(--split-columns) lg:divide-x" style={{ '--split-columns': columns } as CSSProperties}>
        {panes.map((pane) => (
          <TabsContent key={pane.id} value={pane.id} forceMount className={cn('min-w-0 data-[state=inactive]:hidden lg:px-6 lg:first:pl-0 lg:last:pr-0 lg:data-[state=inactive]:block', pane.className)}>{pane.content}</TabsContent>
        ))}
      </div>
    </Tabs>
  )
}
