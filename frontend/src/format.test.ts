import { describe, expect, it } from 'vitest'

import { formatDate, humanise, usd, usdCompact, usdPrecise } from './format'

describe('usd', () => {
  it('renders minor units as whole dollars', () => {
    expect(usd(8_500_000)).toBe('$85,000')
  })

  it('rounds cents away for headline figures', () => {
    expect(usd(8_500_050)).toBe('$85,001')
  })

  it('handles zero', () => {
    expect(usd(0)).toBe('$0')
  })
})

describe('usdPrecise', () => {
  it('keeps cents where they matter', () => {
    expect(usdPrecise(8_500_011)).toBe('$85,000.11')
  })
})

describe('usdCompact', () => {
  it('abbreviates hundreds of millions to one decimal', () => {
    // $639,956,226 - headline tiles want a figure that fits, not precision.
    expect(usdCompact(63_995_622_600)).toBe('$640.0M')
  })

  it('abbreviates millions', () => {
    expect(usdCompact(23_697_110_800)).toBe('$237.0M')
  })

  it('switches to billions above a thousand million', () => {
    expect(usdCompact(150_000_000_000)).toBe('$1.5B')
  })

  it('abbreviates thousands', () => {
    expect(usdCompact(8_500_000)).toBe('$85.0K')
  })

  it('leaves small amounts alone', () => {
    expect(usdCompact(50_000)).toBe('$500')
  })
})

describe('humanise', () => {
  it('turns an enum value into a label', () => {
    expect(humanise('annual_review')).toBe('Annual review')
    expect(humanise('market_adjustment')).toBe('Market adjustment')
    expect(humanise('promotion')).toBe('Promotion')
  })
})

describe('formatDate', () => {
  it('renders an ISO date without shifting it across a timezone', () => {
    // Parsing '2022-04-01' as UTC then rendering locally can land on 31 March.
    expect(formatDate('2022-04-01')).toBe('1 Apr 2022')
  })

  it('handles the first day of the year', () => {
    expect(formatDate('2026-01-01')).toBe('1 Jan 2026')
  })
})
