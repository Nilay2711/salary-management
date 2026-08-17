import type { ReactNode } from 'react'
import { MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { EmployeeDirectory } from './EmployeeDirectory'

const META = {
  departments: ['Engineering', 'Sales'],
  levels: ['L1', 'L2', 'L3'],
  reasons: ['initial', 'annual_review', 'promotion'],
  countries: ['IN', 'JP'],
  currencies: [{ code: 'JPY', name: 'Japanese Yen', minor_unit_exponent: 0 }],
}

const PAGE = {
  items: [
    {
      employee_code: 'ACME-00011',
      full_name: 'Kenji Tanaka',
      email: 'kenji@acme.example',
      department: 'Engineering',
      level: 'L6',
      country_code: 'JP',
      currency_code: 'JPY',
      hire_date: '2019-04-01',
      is_active: true,
      current_salary: {
        amount_minor: 15_000_000,
        currency_code: 'JPY',
        formatted: '15,000,000 JPY',
        usd_amount_minor: 10_050_000,
        effective_from: '2023-01-01',
        reason: 'promotion',
      },
    },
    {
      employee_code: 'ACME-00012',
      full_name: 'Mei Chen',
      email: 'mei@acme.example',
      department: 'Sales',
      level: 'L1',
      country_code: 'IN',
      currency_code: 'INR',
      hire_date: '2026-06-01',
      is_active: true,
      current_salary: null,
    },
  ],
  total: 2,
  page: 1,
  page_size: 25,
}

function stubApi() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => ({
      ok: true,
      status: 200,
      json: async () => (url.startsWith('/api/meta') ? META : PAGE),
    })),
  )
}

function renderDirectory(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })

  return render(
    <MantineProvider>
      <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>
    </MantineProvider>,
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('EmployeeDirectory', () => {
  it('renders employees returned by the server', async () => {
    stubApi()
    renderDirectory(<EmployeeDirectory />)

    expect(await screen.findByText('Kenji Tanaka')).toBeInTheDocument()
    expect(screen.getByText('ACME-00011')).toBeInTheDocument()
  })

  it('shows the local amount exactly as the server formatted it', async () => {
    // The guard against reimplementing minor-unit exponents in TypeScript.
    // JPY has no minor unit, so 15,000,000 yen must render whole. Any
    // client-side division by 100 would show 150,000.00 here.
    stubApi()
    renderDirectory(<EmployeeDirectory />)

    expect(await screen.findByText('15,000,000 JPY')).toBeInTheDocument()
    expect(screen.queryByText('150,000.00 JPY')).not.toBeInTheDocument()
  })

  it('converts to USD for the comparison column', async () => {
    stubApi()
    renderDirectory(<EmployeeDirectory />)

    expect(await screen.findByText('$100,500')).toBeInTheDocument()
  })

  it('shows a placeholder for an employee with no salary on record', async () => {
    stubApi()
    renderDirectory(<EmployeeDirectory />)

    expect(await screen.findByText('Mei Chen')).toBeInTheDocument()
    // Two dashes: local and USD columns for the unpaid future hire.
    expect(screen.getAllByText('—')).toHaveLength(2)
  })

  it('reports the total match count, not the page size', async () => {
    stubApi()
    renderDirectory(<EmployeeDirectory />)

    expect(await screen.findByText('2 employees')).toBeInTheDocument()
  })
})
