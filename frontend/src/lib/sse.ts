export interface SseEvent {
  event: string
  data: unknown
}

/**
 * Parses a single SSE frame (the text between two `\n\n` separators). Exported
 * standalone so it can be unit-tested without a real `Response`/stream.
 */
export function parseSseFrame(frame: string): SseEvent | null {
  if (!frame.trim()) return null

  let eventName = 'message'
  let dataLine = ''
  for (const line of frame.split('\n')) {
    if (line.startsWith('event:')) {
      eventName = line.slice('event:'.length).trim()
    } else if (line.startsWith('data:')) {
      dataLine = line.slice('data:'.length).trim()
    }
  }
  if (!dataLine) return null

  try {
    return { event: eventName, data: JSON.parse(dataLine) }
  } catch {
    return null
  }
}

/**
 * Reads a `text/event-stream` response body as an async sequence of parsed
 * events. Shared by Stream A (submissions) today; Stream B (chat) can reuse
 * it once the follow-up chat lands.
 */
export async function* readSseStream(response: Response): AsyncGenerator<SseEvent> {
  const body = response.body
  if (!body) return

  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const frames = buffer.split('\n\n')
    buffer = frames.pop() ?? ''
    for (const frame of frames) {
      const parsed = parseSseFrame(frame)
      if (parsed) yield parsed
    }
  }

  const trailing = parseSseFrame(buffer)
  if (trailing) yield trailing
}
