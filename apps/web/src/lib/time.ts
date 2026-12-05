import type { Locale } from '@/lib/i18n'

/** A recorded instant in Malaysia time, whatever the device clock says: "5 Dec 2026, 3:04 pm MYT". */
export function formatMyt(iso: string, locale: Locale = 'en') {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return `${new Intl.DateTimeFormat(locale === 'ms' ? 'ms-MY' : 'en-MY', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kuala_Lumpur' }).format(date)} MYT`
}
/** A sample resit: the same time of day, a week after `endsAt`, for three hours, as `datetime-local` values in Malaysia time. */
export function sampleResit(endsAt: string) {
  const local = (ms: number) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Kuala_Lumpur', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(ms).replace(' ', 'T')
  const start = new Date(endsAt).getTime() + 7 * 86_400_000
  return { start: local(start), end: local(start + 3 * 3_600_000) }
}
