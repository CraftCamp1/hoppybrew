/**
 * Reading the AI chat's answer as it is written.
 *
 * `POST /ai/chat` answers with server-sent events. `EventSource` can only GET
 * and cannot carry a question, so this reads the body of an ordinary `fetch`
 * (which also goes through the auth plugin's wrapper like every request).
 */
import type { AiEvent } from '@/types/aiChat'

/** The events of a response body, in order, as each one is complete. */
export async function* readAiEvents<Event = AiEvent>(body: ReadableStream<Uint8Array>): AsyncGenerator<Event> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let rest = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return
      rest += decoder.decode(value, { stream: true })
      const lines = rest.split('\n')
      rest = lines.pop() ?? ''
      for (const line of lines) {
        // Each event is one `data:` line. Comments keep the connection open.
        if (!line.startsWith('data: ')) continue
        yield JSON.parse(line.slice(6)) as Event
      }
    }
  } finally {
    reader.releaseLock()
  }
}
