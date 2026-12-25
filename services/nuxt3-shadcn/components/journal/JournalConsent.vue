<script setup lang="ts">
/**
 * Before the first photo goes out: who receives it. Asked once a person, and
 * again when the administrator chooses another provider or address; the server
 * remembers it and refuses to send a photo without it.
 */
import { ref } from 'vue'
import { Button } from '@/components/ui/button'
import { useJournalReading } from '@/composables/useJournalReading'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

const emit = defineEmits<{ agreed: []; cancel: [] }>()

const { to, dailyLimit, agree } = useJournalReading()
const busy = ref(false)
const failure = ref('')

async function yes() {
  busy.value = true
  failure.value = ''
  try {
    await agree()
    emit('agreed')
  } catch (error) {
    failure.value = errorMessage(error, tx('That did not work. Try again.'))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="space-y-3 rounded-lg border p-4 text-sm" role="group" aria-labelledby="journal-consent-title" data-testid="journal-consent">
    <p id="journal-consent-title" class="font-semibold">Send your photo to {{ to }}?</p>
    <p>
      To read a photo, HoppyBrew sends it to <strong class="break-words">{{ to }}</strong>, the AI your administrator chose.
      The photo leaves this server. Everything in the picture goes along, also people in the background.
    </p>
    <p class="text-muted-foreground">
      Your name, your notes, the place and the time are not sent. A photo counts as one of your {{ dailyLimit }} AI questions a
      day. You are asked again if the AI changes.
    </p>
    <p v-if="failure" class="text-destructive" role="alert">{{ failure }}</p>
    <div class="flex gap-2">
      <Button type="button" variant="outline" class="h-11 flex-1 sm:flex-none" :disabled="busy" data-testid="journal-consent-no" @click="emit('cancel')">Not now</Button>
      <Button type="button" class="h-11 flex-1 sm:flex-none" :disabled="busy" data-testid="journal-consent-yes" @click="yes">Yes, send it</Button>
    </div>
  </div>
</template>
