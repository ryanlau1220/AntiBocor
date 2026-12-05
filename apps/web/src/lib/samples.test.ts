import { afterEach, describe, expect, it, vi } from 'vitest'
import { sampleFile } from './samples'
afterEach(() => vi.unstubAllGlobals())
describe('sampleFile', () => {
  it('names the file from X-Filename', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('hello', { headers: { 'Content-Type': 'text/plain; charset=utf-8', 'X-Filename': 'a.txt' } })))
    const file = await sampleFile('/api/sources/sample')
    expect(file.name).toBe('a.txt')
    expect(file.type).toBe('text/plain')
    expect(await file.text()).toBe('hello')
  })
  it('falls back to the last path segment', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('x', { headers: { 'Content-Type': 'image/jpeg' } })))
    expect((await sampleFile('/api/demo-evidence/cropped-question')).name).toBe('cropped-question')
  })
  it('throws the API detail', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Response.json({ detail: 'Compile papers first' }, { status: 409 })))
    await expect(sampleFile('/api/demo-evidence/x')).rejects.toThrow('Compile papers first')
  })
  it('throws the status without a detail', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('boom', { status: 500 })))
    await expect(sampleFile('/api/x')).rejects.toThrow('Request failed (500)')
  })
})
