export async function apiRequest<T = any>(
  url: string,
  options: RequestInit = {},
): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }
  const resp = await fetch(url, { ...options, headers })
  if (!resp.ok) {
    let detail: any = `HTTP ${resp.status}`
    try {
      const data = await resp.json()
      detail = data.detail ?? detail
    } catch {
      // ignore
    }
    const err: any = new Error(typeof detail === 'string' ? detail : detail?.message || `HTTP ${resp.status}`)
    err.status = resp.status
    err.detail = detail
    throw err
  }
  const contentType = resp.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    return (await resp.json()) as T
  }
  return (await resp.text()) as unknown as T
}

export interface SSEHandlers {
  onEvent: (event: string, data: any) => void
  onError?: (err: Error) => void
  signal?: AbortSignal
}

export async function streamChatSSE(payload: Record<string, any>, handlers: SSEHandlers): Promise<void> {
  const resp = await fetch('/api/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal: handlers.signal,
  })
  if (!resp.ok) {
    let detail: any = `HTTP ${resp.status}`
    try {
      const data = await resp.json()
      detail = data.detail ?? detail
    } catch {
      // ignore
    }
    const err: any = new Error(typeof detail === 'string' ? detail : detail?.message || `HTTP ${resp.status}`)
    err.status = resp.status
    err.detail = detail
    throw err
  }

  const reader = resp.body?.getReader()
  if (!reader) return

  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    let sepIdx: number
    while ((sepIdx = buffer.indexOf('\n\n')) !== -1) {
      const block = buffer.slice(0, sepIdx)
      buffer = buffer.slice(sepIdx + 2)

      let eventName = 'message'
      const dataLines: string[] = []
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) {
          eventName = line.slice(6).trim()
        } else if (line.startsWith('data:')) {
          dataLines.push(line.slice(5).trim())
        }
      }
      if (dataLines.length > 0) {
        try {
          const parsed = JSON.parse(dataLines.join('\n'))
          handlers.onEvent(eventName, parsed)
        } catch {
          handlers.onEvent(eventName, { raw: dataLines.join('\n') })
        }
      }
    }
  }
}
