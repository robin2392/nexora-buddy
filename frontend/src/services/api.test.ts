import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api } from './api'
import { chatApi } from './chat'

function mockFetch(status: number, body?: unknown) {
  const fn = vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    statusText: 'x',
    json: async () => {
      if (body === undefined) throw new Error('no body')
      return body
    },
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

afterEach(() => vi.unstubAllGlobals())

describe('api client', () => {
  it('sends the session cookie and JSON headers', async () => {
    const fetchMock = mockFetch(200, { ok: true })
    await api.get('/api/x')
    const [, init] = fetchMock.mock.calls[0]
    expect(init.credentials).toBe('include')
    expect(init.headers['Content-Type']).toBe('application/json')
  })

  it('surfaces the server detail message', async () => {
    mockFetch(503, { detail: 'The assistant is not available right now.' })
    await expect(api.get('/api/x')).rejects.toMatchObject({ status: 503, message: 'The assistant is not available right now.' })
  })

  it('does not show raw validation structures', async () => {
    mockFetch(422, { detail: [{ loc: ['body', 'message'], msg: 'x' }] })
    await expect(api.post('/api/x', {})).rejects.toMatchObject({ status: 422, message: 'Please check your input and try again.' })
  })

  it('falls back to a generic message for non-JSON errors', async () => {
    mockFetch(500)
    await expect(api.get('/api/x')).rejects.toBeInstanceOf(ApiError)
    await expect(api.get('/api/x')).rejects.toMatchObject({ message: 'Something went wrong. Please try again.' })
  })

  it('reports an unreachable server', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(api.get('/api/x')).rejects.toMatchObject({ status: 0, message: expect.stringContaining('Cannot reach the server') })
  })

  it('handles 204 No Content', async () => {
    mockFetch(204)
    await expect(api.del('/api/x')).resolves.toBeUndefined()
  })
})

describe('chat service', () => {
  it('sends only the message and conversation id, never an identity or role', async () => {
    const fetchMock = mockFetch(200, {})
    await chatApi.sendMessage('hello', 'a'.repeat(32))
    const body = JSON.parse(fetchMock.mock.calls[0][1].body)
    expect(Object.keys(body).sort()).toEqual(['conversation_id', 'message'])
    await chatApi.sendMessage('hello', null)
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ message: 'hello' })
  })
})
