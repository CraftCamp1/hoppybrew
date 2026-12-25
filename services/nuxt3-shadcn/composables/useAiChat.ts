/**
 * The AI chat (docs/ai-chat.md): whether there is one, the open conversation
 * and the answer being written.
 *
 * One state for the whole app, outside any component: closing the panel or
 * going to another page does not stop an answer, and the panel, its button and
 * the page being looked at share it. It belongs to whoever is signed in and is
 * dropped with them (`reset`).
 *
 * The browser talks to HoppyBrew's own server only. The provider, its address
 * and its key are the server's business.
 */
import { computed, effectScope, onScopeDispose, reactive, toRefs, watch } from 'vue'
import { requestApiJson, sendApiRequest, ApiError } from '@/composables/useApi'
import { readAiEvents } from '@/composables/aiStream'
import { errorMessage } from '@/lib/errors'
import type {
  AiChatDetail,
  AiChatSummary,
  AiMessage,
  AiPageRef,
  AiProposal,
  AiStatus,
} from '@/types/aiChat'
import { tx } from '@/lib/translate'

/** The page the user is on, as that page describes itself. */
export interface AiPage extends AiPageRef {
  name: string
  beverageType?: string | null
  /** Being edited: what is typed but not saved would be lost by an update. */
  editing?: boolean
  /** Read the page's data again, after an accepted change. */
  reload?: () => unknown
}

const OFF: AiStatus = { enabled: false }

const fresh = () => ({
  status: OFF,
  open: false,
  chatId: null as number | null,
  messages: [] as AiMessage[],
  /** A question is on its way or its answer is being written. */
  busy: false,
  stopping: false,
  /** What the answer is looking up now, in words. */
  activity: '',
  error: '',
  loadingChat: false,
  draft: '',
})

const state = reactive({
  ...fresh(),
  page: null as AiPage | null,
  includePage: true,
})

let statusAsked: Promise<void> | null = null
let abort: AbortController | null = null
let localId = -1
let pageOwner: object | null = null
let watching: ReturnType<typeof effectScope> | null = null

/** Forget everything: signed out, or somebody else signed in. */
export function resetAiChat() {
  abort?.abort()
  abort = null
  statusAsked = null
  Object.assign(state, fresh(), { includePage: true })
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export function useAiChat() {
  const { buildUrl } = useApiConfig()

  // -- is there a chat? -------------------------------------------------------

  async function askStatus() {
    try {
      const answer = await requestApiJson<AiStatus | null>(buildUrl('/ai/status'))
      // Anything that is not a clear yes is a no.
      state.status = answer?.enabled === true ? answer : OFF
    } catch (e) {
      // Refused is a no. Without an answer it stays as it was, and the next
      // one who wants to know asks again.
      if (e instanceof ApiError) state.status = OFF
      else statusAsked = null
    }
    if (!state.status.enabled) state.open = false
  }

  /** Once per signed-in session; `force` after the settings changed. */
  function loadStatus(force = false): Promise<void> {
    if (!statusAsked || force) statusAsked = askStatus()
    return statusAsked
  }

  if (import.meta.client && !watching) {
    const { user, loaded } = useCurrentUser()
    watching = effectScope(true)
    watching.run(() =>
      watch([() => user.value?.id, loaded], ([id, isLoaded], [oldId, wasLoaded]) => {
        if (id === oldId && isLoaded === wasLoaded) return
        if (wasLoaded) resetAiChat()
        if (isLoaded) loadStatus()
      })
    )
  }

  // -- the conversation -------------------------------------------------------

  function newChat() {
    if (state.busy) return
    Object.assign(state, { chatId: null, messages: [], error: '', activity: '' })
  }

  async function openChat(id: number) {
    if (state.busy) return
    state.loadingChat = true
    state.error = ''
    try {
      const chat = await requestApiJson<AiChatDetail>(buildUrl(`/ai/chats/${id}`))
      state.chatId = chat.id
      state.messages = chat.messages
    } catch (e) {
      state.error = errorMessage(e, tx('The chat could not be loaded.'))
    } finally {
      state.loadingChat = false
    }
  }

  function blank(role: AiMessage['role'], text: string): AiMessage {
    return { id: localId--, role, text, status: 'complete', tools: [], proposals: [] }
  }

  async function send(text: string) {
    const question = text.trim()
    if (!question || state.busy) return
    const page = state.includePage ? state.page : null
    Object.assign(state, { busy: true, stopping: false, error: '', activity: tx('Thinking') })
    const asked = blank('user', question)
    if (page) asked.context = { kind: page.kind, id: page.id, name: page.name }
    state.messages.push(asked, blank('assistant', ''))
    // Through the reactive array, or the page would not see it change.
    const answer = state.messages[state.messages.length - 1] as AiMessage
    const control = new AbortController()
    abort = control
    let finished = false
    try {
      const response = await sendApiRequest(buildUrl('/ai/chat'), {
        ...json('POST', {
          text: question,
          ...(state.chatId === null ? {} : { chat_id: state.chatId }),
          ...(page ? { context: { kind: page.kind, id: page.id } } : {}),
        }),
        signal: control.signal,
      })
      if (!response.body) throw new Error(tx('The answer could not be read.'))
      for await (const event of readAiEvents(response.body)) {
        if (control.signal.aborted) return
        if (event.type === 'start') {
          state.chatId = event.chat_id
        } else if (event.type === 'text') {
          answer.text += event.delta
          state.activity = ''
        } else if (event.type === 'tool') {
          state.activity = event.label
        } else if (event.type === 'proposal') {
          // A later proposal in one answer takes the place of the one before.
          answer.proposals = [
            ...answer.proposals.filter(
              (p) => p.recipe_id !== event.proposal.recipe_id || p.batch_id !== event.proposal.batch_id
            ),
            event.proposal,
          ]
        } else if (event.type === 'error') {
          finished = true
          answer.status = 'error'
          answer.notice = { code: event.code, message: event.message }
        } else if (event.type === 'done') {
          finished = true
          if (event.message) Object.assign(answer, event.message)
        }
      }
      if (!finished) throw new Error(tx('The connection was lost before the answer was complete.'))
    } catch (e) {
      if (control.signal.aborted) return
      if (e instanceof ApiError) {
        // Refused: nothing was asked. The question goes back into the box.
        state.messages.splice(-2, 2)
        if (!state.draft) state.draft = question
        state.error = e.message
        if (e.status === 404) loadStatus(true)
      } else {
        answer.status = 'error'
        answer.notice = {
          code: 'connection',
          message: errorMessage(e, tx('The connection was lost before the answer was complete.')),
        }
      }
    } finally {
      if (abort === control) {
        abort = null
        Object.assign(state, { busy: false, stopping: false, activity: '' })
        // The count of today's questions.
        if (state.status.enabled) loadStatus(true)
      }
    }
  }

  /** Ask the server to stop; the answer so far still arrives. */
  async function stop() {
    if (!state.busy || state.stopping) return
    state.stopping = true
    const control = abort
    try {
      if (state.chatId === null) throw new Error('not begun')
      await sendApiRequest(buildUrl(`/ai/chats/${state.chatId}/stop`), { method: 'POST' })
      // Then the stream ends by itself. If it does not, hang up.
      await new Promise((resolve) => setTimeout(resolve, 5000))
    } catch {
      // Hanging up stops it too.
    }
    if (control && abort === control && state.busy) {
      control.abort()
      abort = null
      const answer = state.messages[state.messages.length - 1]
      if (answer) answer.status = 'stopped'
      Object.assign(state, { busy: false, stopping: false, activity: '' })
    }
  }

  // -- the history --------------------------------------------------------------

  const listChats = () => requestApiJson<AiChatSummary[]>(buildUrl('/ai/chats'))

  async function deleteChat(id: number) {
    await sendApiRequest(buildUrl(`/ai/chats/${id}`), { method: 'DELETE' })
    if (state.chatId === id && !state.busy) newChat()
  }

  async function deleteAllChats() {
    await sendApiRequest(buildUrl('/ai/chats'), { method: 'DELETE' })
    newChat()
  }

  // -- proposals ----------------------------------------------------------------

  function put(proposal: AiProposal) {
    for (const message of state.messages) {
      const index = message.proposals.findIndex((p) => p.id === proposal.id)
      if (index >= 0) message.proposals[index] = proposal
    }
  }

  /** The user's click. Throws the server's sentence when it is refused. */
  async function accept(proposal: AiProposal, mode: 'update' | 'new') {
    try {
      const saved = await requestApiJson<AiProposal>(
        buildUrl(`/ai/proposals/${proposal.id}/accept`),
        json('POST', { mode })
      )
      put(saved)
      const page = state.page
      const changed = saved.kind === 'batch' ? saved.batch_id : saved.recipe_id
      const kind = saved.kind === 'batch' ? 'batch' : 'recipe'
      if (mode === 'update' && page?.kind === kind && page.id === changed) {
        await page.reload?.()
      }
    } catch (e) {
      // It was decided elsewhere, or what it was for has changed: show how it is.
      if (e instanceof ApiError && e.status === 409 && state.chatId !== null) {
        const chat = await requestApiJson<AiChatDetail>(
          buildUrl(`/ai/chats/${state.chatId}`)
        ).catch(() => null)
        chat?.messages.flatMap((message) => message.proposals).forEach(put)
      }
      throw e
    }
  }

  async function dismiss(proposal: AiProposal) {
    put(
      await requestApiJson<AiProposal>(buildUrl(`/ai/proposals/${proposal.id}/dismiss`), {
        method: 'POST',
      })
    )
  }

  return {
    ...toRefs(state),
    enabled: computed(() => state.status.enabled),
    loadStatus,
    newChat,
    openChat,
    send,
    stop,
    listChats,
    deleteChat,
    deleteAllChats,
    accept,
    dismiss,
  }
}

/**
 * Tell the chat which recipe or batch this page shows. Called by the page
 * itself; `null` while there is nothing to show, and gone when the page is.
 */
export function useAiPage(page: () => AiPage | null) {
  const me = {}
  watch(
    page,
    (now) => {
      pageOwner = me
      state.page = now
    },
    { immediate: true }
  )
  onScopeDispose(() => {
    // The next page may have introduced itself before this one is gone.
    if (pageOwner === me) state.page = null
  })
}
