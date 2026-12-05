import { ChevronDown } from 'lucide-react'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'
/** A native select (keyboard, mobile and form semantics intact) drawn with the product's chevron instead of the browser arrow. Width classes apply to the wrapper. */
export function NativeSelect({ className, children, ...props }: ComponentProps<'select'>) {
  return (
    <span className={cn('relative flex min-w-0 items-center', className)}>
      <select
        data-slot="native-select"
        className="h-10 w-full min-w-0 appearance-none rounded-md border border-input bg-sheet py-1 pr-8 pl-3 text-sm text-ink outline-none transition-shadow focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50"
        {...props}
      >{children}</select>
      <ChevronDown aria-hidden="true" className="pointer-events-none absolute right-2.5 size-4 text-ink-soft" />
    </span>
  )
}
