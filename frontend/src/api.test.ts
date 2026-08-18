import { afterEach, describe, expect, it, vi } from 'vitest'

import { api, queryString } from './api'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('queryString', () => {
  it('includes values that are set', () => {
    expect(queryString({ page: 2, sort: 'salary_desc' })).toBe('page=2&sort=salary_desc')
  })

  it('drops empty, null and undefined values', () => {
    // An empty filter must not become `department=` - the server would treat
    // that as a filter on the empty string and return nothing.
    const result = queryString({
      search: '',
      department: null,
      level: undefined,
      page: 1,
    })

    expect(result).toBe('page=1')
  })

  it('keeps false, which is a meaningful filter value', () => {
    expect(queryString({ is_active: false })).toBe('is_active=false')
  })

  it('keeps zero', () => {
    expect(queryString({ limit: 0 })).toBe('limit=0')
  })
})

describe('request errors', () => {
  it("surfaces the server's detail message", async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 400,
        json: async () => ({ detail: 'Currency XYZ is not configured' }),
      }),
    )

    await expect(api.overview()).rejects.toThrow('Currency XYZ is not configured')
  })

  it('joins validation errors, which arrive as a list of objects', async () => {
    // Rendering the list directly would show "[object Object]".
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 422,
        json: async () => ({
          detail: [
            { type: 'decimal_parsing', loc: ['body', 'amount'], msg: 'Input should be a valid decimal' },
          ],
        }),
      }),
    )

    await expect(api.overview()).rejects.toThrow('Input should be a valid decimal')
  })

  it('falls back to the status code when there is no detail', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 500,
        json: async () => {
          throw new Error('not json')
        },
      }),
    )

    await expect(api.overview()).rejects.toThrow('Request failed (500)')
  })
})
