import type { Locale } from '@/lib/i18n'

/** A recorded instant in Malaysia time, whatever the device clock says: "5 Dec 2026, 3:04 pm MYT". */
export function formatMyt(iso: string, locale: Locale = 'en') {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return `${new Intl.DateTimeFormat(locale === 'ms' ? 'ms-MY' : 'en-MY', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kuala_Lumpur' }).format(date)} MYT`
}
