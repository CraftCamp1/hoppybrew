<script setup lang="ts">
/**
 * What is only on this phone, and what would bring it to the server. Shows
 * nothing when everything is there.
 */
import { computed } from 'vue'
import { Icon } from '#components'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { markSignedOut } from '@/composables/useCurrentUser'
import { useJournal, type UnsavedPhoto } from '@/composables/useJournal'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

const { entries, owner, loaded, kept, littleSpace, syncing, lastEnd, unsaved, waiting, sync, keepUnsaved } = useJournal()
const route = useRoute()

const refused = computed(() => entries.value.filter((entry) => entry.problem).length)
/** What a connection, or signing in, would bring along. */
const queued = computed(() => waiting.value - refused.value)

const line = computed<{ icon: string; text: string; action?: 'retry' | 'sign-in' } | null>(() => {
  const count = queued.value
  const waiting = (one: string, many: string) => (count === 1 ? one : many)
  if (lastEnd.value === 'signed-out') {
    return { icon: 'lucide:log-in', action: 'sign-in', text: count ? waiting(tx('1 drink waits on this phone. Sign in to upload.'), tx('{0} drinks wait on this phone. Sign in to upload.', [count])) : tx('You are signed out. What you add stays on this phone until you sign in.') }
  }
  if (lastEnd.value === 'access-expired') {
    return { icon: 'lucide:log-in', text: count ? waiting(tx('1 drink waits on this phone until you sign in again.'), tx('{0} drinks wait on this phone until you sign in again.', [count])) : tx('What you add stays on this phone until you sign in again.') }
  }
  if (syncing.value && queued.value) return { icon: 'lucide:cloud-upload', text: tx('Uploading. {0} to go.', [plural(count, 'drink')]) }
  if (lastEnd.value === 'offline') {
    return queued.value
      ? { icon: 'lucide:cloud-off', action: 'retry', text: waiting(tx('No connection. 1 drink waits on this phone and will be uploaded later.'), tx('No connection. {0} drinks wait on this phone and will be uploaded later.', [count])) }
      : { icon: 'lucide:cloud-off', action: 'retry', text: tx('No connection. What you add is kept on this phone and uploaded later.') }
  }
  return queued.value ? { icon: 'lucide:cloud-upload', text: waiting(tx('1 drink waits to be uploaded.'), tx('{0} drinks wait to be uploaded.', [count])) } : null
})

/**
 * Only from here, and not by itself: somebody who is writing goes on, and what
 * they write is kept. The app has to know first, or it would skip the form.
 */
function signIn() {
  markSignedOut()
  navigateTo(`/login?redirect=${encodeURIComponent(route.fullPath)}`)
}

/** Last resort: the photo as a file, in the phone's own downloads. */
function saveToPhone({ photo }: UnsavedPhoto) {
  const url = URL.createObjectURL(new Blob([photo.picture], { type: 'image/jpeg' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `drink-${(photo.takenAt ?? new Date().toISOString()).slice(0, 10)}.jpg`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
</script>

<template>
  <div class="space-y-3" data-testid="journal-status">
    <Alert v-for="one in unsaved" :key="one.id" variant="destructive" data-testid="journal-unsaved">
      <Icon name="lucide:triangle-alert" class="h-4 w-4" aria-hidden="true" />
      <AlertTitle>This photo is not saved</AlertTitle>
      <AlertDescription class="space-y-3">
        <p>This phone has no room for it. It is gone when you close this page. Save it as a file, or make room and try again.</p>
        <div class="flex flex-wrap gap-2">
          <Button type="button" class="h-11" @click="saveToPhone(one)">Save as a file</Button>
          <Button type="button" variant="outline" class="h-11 text-foreground" @click="keepUnsaved(one)">Try again</Button>
        </div>
      </AlertDescription>
    </Alert>

    <Alert v-if="loaded && owner === null" data-testid="journal-no-owner">
      <Icon name="lucide:cloud-off" class="h-4 w-4" aria-hidden="true" />
      <AlertTitle>Open HoppyBrew once with a connection</AlertTitle>
      <AlertDescription>Then this phone knows whose journal it is, and you can add drinks anywhere.</AlertDescription>
    </Alert>
    <Alert v-else-if="!kept" variant="destructive" data-testid="journal-not-kept">
      <Icon name="lucide:triangle-alert" class="h-4 w-4" aria-hidden="true" />
      <AlertTitle>This browser keeps nothing when you close it</AlertTitle>
      <AlertDescription>Private browsing does that. Keep this page open until your photos are uploaded, or use a normal window.</AlertDescription>
    </Alert>
    <Alert v-else-if="littleSpace" variant="destructive" data-testid="journal-little-space">
      <Icon name="lucide:triangle-alert" class="h-4 w-4" aria-hidden="true" />
      <AlertTitle>This phone is almost full</AlertTitle>
      <AlertDescription>The next photos may not fit. Make room, or upload what waits first.</AlertDescription>
    </Alert>

    <div
      v-if="line && owner !== null"
      class="flex items-center gap-3 rounded-lg border bg-muted/50 px-3 py-2 text-sm"
      role="status"
      data-testid="journal-waiting"
    >
      <Icon :name="line.icon" class="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
      <span class="min-w-0 flex-1">{{ line.text }}</span>
      <Button v-if="line.action === 'retry'" type="button" variant="outline" class="h-11 shrink-0" :disabled="syncing" data-testid="journal-retry" @click="sync()">
        Try now
      </Button>
      <Button v-else-if="line.action === 'sign-in'" type="button" class="h-11 shrink-0" data-testid="journal-sign-in" @click="signIn">Sign in</Button>
    </div>
    <p v-if="refused" class="flex items-center gap-2 text-sm text-destructive" role="alert" data-testid="journal-refused">
      <Icon name="lucide:circle-alert" class="h-4 w-4 shrink-0" aria-hidden="true" />
      {{ refused === 1 ? '1 drink could not be uploaded. Open it to see why.' : `${refused} drinks could not be uploaded. Open them to see why.` }}
    </p>
  </div>
</template>
