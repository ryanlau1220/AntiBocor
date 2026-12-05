import { LoaderCircle } from 'lucide-react'
import { cn } from '@/lib/utils'
/** The busy marker shown in place of trailing dots on a working button or status. */
export function Spinner({ className }: { className?: string }) {
  return <LoaderCircle aria-hidden="true" className={cn('animate-spin motion-reduce:animate-none', className)} />
}
