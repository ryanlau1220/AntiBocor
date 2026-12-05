import { Link } from '@tanstack/react-router'
import { ArrowLeft } from 'lucide-react'
import { Button } from '@/components/ui/button'

/** REC-04: Studio opened from a recovery shortage keeps the incident, so the operator can go back and recompile. */
export function RecoveryReturn({ incident }: { incident?: string }) {
  if (!incident) return null
  return <Button asChild variant="outline" size="sm" className="mb-4"><Link to="/recovery" search={{ incident }}><ArrowLeft aria-hidden="true" /> Back to recovery to recompile</Link></Button>
}
