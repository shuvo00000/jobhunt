export function formatDate(value: string | null | undefined): string {
  if (!value) return ''
  const date = new Date(value.length === 10 ? `${value}T00:00` : value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function formatDateTime(value: string): string {
  const time = new Date(value).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
  return value.length === 10 ? formatDate(value) : `${formatDate(value)}, ${time}`
}

export const capitalise = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

export const SOURCE_NAMES: Record<string, string> = {
  adzuna: 'Adzuna', reed: 'Reed', greenhouse: 'Greenhouse', lever: 'Lever', manual: 'Added by you',
}
export const sourceName = (source: string) => SOURCE_NAMES[source] ?? capitalise(source)
