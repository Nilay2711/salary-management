/**
 * Display formatting for base-currency amounts.
 *
 * Only USD is formatted here, and USD always has two decimal places, so this
 * is the one safe place to divide by 100. Local-currency amounts arrive
 * preformatted from the server, which knows each currency's exponent.
 */

const usdFormatter = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  maximumFractionDigits: 0,
})

const usdPreciseFormatter = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
})

/** USD minor units as a whole-dollar figure, e.g. "$85,000". */
export function usd(minor: number): string {
  return usdFormatter.format(minor / 100)
}

/** USD minor units including cents, e.g. "$85,000.11". */
export function usdPrecise(minor: number): string {
  return usdPreciseFormatter.format(minor / 100)
}

/** Compact figure for headline tiles, e.g. "$639.9M". */
export function usdCompact(minor: number): string {
  const dollars = minor / 100
  if (dollars >= 1_000_000_000) return `$${(dollars / 1_000_000_000).toFixed(1)}B`
  if (dollars >= 1_000_000) return `$${(dollars / 1_000_000).toFixed(1)}M`
  if (dollars >= 1_000) return `$${(dollars / 1_000).toFixed(1)}K`
  return usd(minor)
}

/** "annual_review" -> "Annual review". */
export function humanise(value: string): string {
  const spaced = value.replace(/_/g, ' ')
  return spaced.charAt(0).toUpperCase() + spaced.slice(1)
}

/** ISO date to a readable form, e.g. "1 Apr 2022". */
export function formatDate(iso: string): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}
