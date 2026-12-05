/** Fetch a backend-built sample and wrap it as the File a user would have chosen. */
export async function sampleFile(path: string): Promise<File> {
  const response = await fetch(path)
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(typeof data.detail === 'string' ? data.detail : `Request failed (${response.status})`)
  }
  const blob = await response.blob()
  return new File([blob], response.headers.get('X-Filename') ?? path.split('/').pop()!, { type: blob.type.split(';')[0] })
}
