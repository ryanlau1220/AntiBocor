import type { ReactNode } from 'react'
import { useT } from '@/lib/i18n'
/** Text produced by the backend services. It keeps its original wording and says so. */
export function Diagnostic({ children }: { children: ReactNode }) {
  const t = useT().command
  return <p className="text-ink-soft"><span lang="en">{children}</span> <span className="whitespace-nowrap font-mono text-[10px] uppercase text-muted-foreground">({t.diagnostic})</span></p>
}
