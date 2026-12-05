import type { LucideIcon } from 'lucide-react'
import { EvidenceIcon, MessageIcon } from '@/components/icons'
import { Spinner } from '@/components/ui/spinner'
import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useT } from '@/lib/i18n'
import { sampleFile } from '@/lib/samples'

/** An icon-only control that prefills the input beside it. */
export function SampleButton({ label, icon: Icon, onClick, disabled, showLabel = false }: { label: string; icon: LucideIcon; onClick: () => void | Promise<void>; disabled?: boolean; showLabel?: boolean }) {
  const [pending, setPending] = useState(false)
  async function click() {
    setPending(true)
    try { await onClick() } catch (error) { toast.error(error instanceof Error ? error.message : String(error)) } finally { setPending(false) }
  }
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button type="button" variant="ghost" size={showLabel ? 'sm' : 'icon-sm'} aria-label={label} disabled={disabled || pending} onClick={() => void click()}>
          {pending ? <Spinner /> : <Icon aria-hidden="true" />}
          {showLabel && label}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

/** The leaked photo and leaked message samples, built from the compiled papers. */
export function EvidenceSamples({ onFile, disabled }: { onFile: (file: File) => void | Promise<void>; disabled?: boolean }) {
  const t = useT()
  return (
    <>
      <SampleButton label={t.sample.photo} icon={EvidenceIcon} showLabel disabled={disabled} onClick={async () => onFile(await sampleFile('/api/demo-evidence/cropped-question'))} />
      <SampleButton label={t.sample.message} icon={MessageIcon} disabled={disabled} onClick={async () => onFile(await sampleFile('/api/demo-evidence/retyped-message'))} />
    </>
  )
}
