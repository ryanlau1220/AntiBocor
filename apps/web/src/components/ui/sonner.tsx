import { LoaderCircle } from "lucide-react"
import { Toaster as Sonner, type ToasterProps } from "sonner"
import { ApprovalIcon, LeadIcon, RefusalIcon, UncertainIcon } from "@/components/icons"
function Toaster(props: ToasterProps) {
  return (
    <Sonner
      theme="light"
      className="toaster group"
      icons={{
        success: <ApprovalIcon aria-hidden="true" className="size-4" />,
        error: <RefusalIcon aria-hidden="true" className="size-4" />,
        warning: <UncertainIcon aria-hidden="true" className="size-4" />,
        info: <LeadIcon aria-hidden="true" className="size-4" />,
        loading: <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />,
      }}
      style={{ "--normal-bg": "var(--popover)", "--normal-text": "var(--popover-foreground)", "--normal-border": "var(--border)" } as React.CSSProperties}
      {...props}
    />
  )
}
export { Toaster }
