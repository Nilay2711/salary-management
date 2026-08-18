/**
 * API client and response types.
 *
 * Types mirror the backend's Pydantic schemas. Monetary values are always
 * integer minor units; the display string for a local amount comes from the
 * server, which knows each currency's exponent. The frontend deliberately does
 * not reimplement that logic - duplicating it is how a currency like JPY, with
 * no minor unit, ends up formatted a hundred times wrong.
 */

export type Salary = {
  amount_minor: number
  currency_code: string
  formatted: string
  usd_amount_minor: number
  effective_from: string
  reason: string
}

export type Employee = {
  employee_code: string
  full_name: string
  email: string
  department: string
  level: string
  country_code: string
  currency_code: string
  hire_date: string
  is_active: boolean
  current_salary: Salary | null
}

export type EmployeeDetail = Employee & {
  salary_history: Salary[]
}

export type EmployeePage = {
  items: Employee[]
  total: number
  page: number
  page_size: number
}

export type Meta = {
  departments: string[]
  levels: string[]
  reasons: string[]
  countries: string[]
  currencies: { code: string; name: string; minor_unit_exponent: number }[]
}

export type Overview = {
  as_of: string
  employee_count: number
  total_payroll_usd_minor: number
  median_salary_usd_minor: number
  average_salary_usd_minor: number
  country_count: number
  currency_count: number
}

export type DistributionGroup = {
  key: string
  headcount: number
  total_usd_minor: number
  p25_usd_minor: number
  median_usd_minor: number
  p75_usd_minor: number
}

export type Distribution = {
  as_of: string
  dimension: string
  groups: DistributionGroup[]
}

export type Outlier = {
  employee_code: string
  full_name: string
  department: string
  level: string
  amount_minor: number
  currency_code: string
  usd_amount_minor: number
  band_low_usd_minor: number
  band_high_usd_minor: number
  position: 'below' | 'above'
  deviation_usd_minor: number
}

export type Outliers = {
  as_of: string
  items: Outlier[]
}

export type SalaryChange = {
  amount: string
  currency_code: string
  effective_from: string
  reason: string
  new_level?: string | null
}

/**
 * Turn an error body into something a person can read.
 *
 * FastAPI answers a business-rule failure with `detail` as a string, but a
 * validation failure with `detail` as a list of objects. Rendering the list
 * directly produces "[object Object]", which tells the user nothing.
 */
function errorMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown })?.detail

  if (typeof detail === 'string') return detail

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (item as { msg?: string })?.msg)
      .filter(Boolean)
    if (messages.length) return messages.join('. ')
  }

  return `Request failed (${status})`
}

/** Fetch JSON, surfacing the server's error detail rather than a bare status. */
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })

  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(errorMessage(body, response.status))
  }

  return response.json() as Promise<T>
}

/** Drop empty filter values so they never reach the query string. */
export function queryString(params: Record<string, string | number | boolean | null | undefined>) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== '') {
      search.set(key, String(value))
    }
  }
  return search.toString()
}

export const api = {
  meta: () => request<Meta>('/api/meta'),

  employees: (params: Record<string, string | number | boolean | null | undefined>) =>
    request<EmployeePage>(`/api/employees?${queryString(params)}`),

  employee: (code: string) => request<EmployeeDetail>(`/api/employees/${code}`),

  recordSalaryChange: (code: string, change: SalaryChange) =>
    request<Salary>(`/api/employees/${code}/salaries`, {
      method: 'POST',
      body: JSON.stringify(change),
    }),

  overview: () => request<Overview>('/api/analytics/overview'),

  distribution: (dimension: string) =>
    request<Distribution>(`/api/analytics/distribution?dimension=${dimension}`),

  outliers: (limit = 50) => request<Outliers>(`/api/analytics/outliers?limit=${limit}`),
}
