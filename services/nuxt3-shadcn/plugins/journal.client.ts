/**
 * Sends what the Tasting Journal still has on this phone, on whatever page the
 * app is: when it opens, when it comes back into view, when the connection
 * returns, and every half minute while something waits.
 *
 * It also remembers who is signed in, because the journal has to open without
 * a connection, when nobody can be asked.
 *
 * The code that does the work is only loaded when something waits.
 */
import { watch } from 'vue'
import { useCurrentUser } from '~/composables/useCurrentUser'
import { journalOwner, rememberJournalOwner, waitingCount } from '~/lib/journal/waiting'

export default defineNuxtPlugin((nuxtApp) => {
  const { user, session } = useCurrentUser()

  async function send(afresh = false) {
    const owner = user.value?.id ?? journalOwner()
    if (owner === null || !waitingCount(owner)) return
    if (navigator.onLine === false || session.value === 'signed-out' || document.visibilityState !== 'visible') return
    const { useJournal } = await import('~/composables/useJournal')
    await nuxtApp.runWithContext(() => useJournal().sync({ afresh }))
  }

  watch(user, (now) => {
    if (!now) return
    rememberJournalOwner(now.id)
    send()
  }, { immediate: true })
  window.addEventListener('online', () => send(true))
  document.addEventListener('visibilitychange', () => send())
  setInterval(send, 30_000)
})
