import { describe, expect, it, vi } from 'vitest'

import { createApiClient, dispositionFilename } from './client'
import { ApiError, CLIENT_ERROR_CODES } from './errors'

function clientAnswering(response: Response) {
  const fetchFn = vi.fn<(input: string, init: RequestInit) => Promise<Response>>(() =>
    Promise.resolve(response),
  )
  return { client: createApiClient(fetchFn, '/demo/api/v1'), fetchFn }
}

describe('download', () => {
  it('asks for the given type and returns the body with the file name', async () => {
    const { client, fetchFn } = clientAnswering(
      new Response('a,b\n1,2\n', {
        status: 200,
        headers: {
          'Content-Type': 'text/csv; charset=utf-8',
          'Content-Disposition': 'attachment; filename="sales-performance.csv"',
        },
      }),
    )

    const file = await client.download('/reports/sales-performance/export', 'text/csv', {
      query: { range: 'this_month' },
    })

    expect(file.filename).toBe('sales-performance.csv')
    expect(await file.blob.text()).toBe('a,b\n1,2\n')
    const [url, init] = fetchFn.mock.calls[0] ?? []
    expect(url).toBe('/demo/api/v1/reports/sales-performance/export?range=this_month')
    expect(new Headers(init?.headers).get('Accept')).toBe('text/csv')
    expect(init?.redirect).toBe('error')
    expect(init?.credentials).toBe('same-origin')
  })

  it('turns an ERR-01 answer into an ApiError with its reference ID', async () => {
    const { client } = clientAnswering(
      new Response(
        JSON.stringify({
          error: {
            code: 'permission_denied',
            message: 'You do not have permission.',
            details: [],
            reference_id: 'ref-403',
          },
        }),
        { status: 403, headers: { 'Content-Type': 'application/json' } },
      ),
    )

    const error = await client.download('/x', 'text/csv').catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 403, code: 'permission_denied', referenceId: 'ref-403' })
  })

  it('refuses a success of another type instead of saving it as the file', async () => {
    const { client } = clientAnswering(
      new Response('{"data":[]}', {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )

    await expect(client.download('/x', 'text/csv')).rejects.toMatchObject({
      code: CLIENT_ERROR_CODES.unexpectedResponse,
    })
  })
})

describe('dispositionFilename', () => {
  it('reads quoted and plain names, and drops path parts', () => {
    expect(dispositionFilename('attachment; filename="report.csv"')).toBe('report.csv')
    expect(dispositionFilename('attachment; filename=report.csv')).toBe('report.csv')
    expect(dispositionFilename('attachment; filename="../../etc/passwd"')).toBe('passwd')
    expect(dispositionFilename('attachment; filename="C:\\temp\\x.csv"')).toBe('x.csv')
  })

  it('returns null when no usable name is given', () => {
    expect(dispositionFilename(null)).toBeNull()
    expect(dispositionFilename('attachment')).toBeNull()
    expect(dispositionFilename('attachment; filename=""')).toBeNull()
  })
})
