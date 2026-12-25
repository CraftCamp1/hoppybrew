<script setup lang="ts">
/** One drink in the journal's list; tapping it opens it. */
import { computed } from 'vue'
import { Icon } from '#components'
import JournalPhotoImage from '@/components/journal/JournalPhotoImage.vue'
import { flavourName } from '@/lib/flavours'
import { DRINK_AGAIN, type JournalEntry } from '@/lib/journal/entries'
import { tx } from '@/lib/translate'

const props = defineProps<{ entry: JournalEntry }>()
defineEmits<{ open: [] }>()

const again = computed(() => DRINK_AGAIN.find(({ value }) => value === props.entry.drink_again))
const name = computed(() => props.entry.drink_name || props.entry.notes || tx('No name yet'))
const from = computed(() => [props.entry.brewery, props.entry.style].filter(Boolean).join(' · '))
const flavours = computed(() => {
  const names = props.entry.flavours.map(({ key }) => flavourName(key))
  return names.length > 3 ? `${names.slice(0, 3).join(', ')} +${names.length - 3}` : names.join(', ')
})
</script>

<template>
  <button
    type="button"
    class="flex w-full items-center gap-3 rounded-lg border bg-card p-2 text-left text-card-foreground transition-colors hover:bg-accent/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    data-testid="journal-card"
    @click="$emit('open')"
  >
    <JournalPhotoImage
      v-if="entry.photos.length"
      :photo="entry.photos[0]"
      alt=""
      class="h-16 w-16 shrink-0 rounded-md"
    />
    <span v-else class="flex h-16 w-16 shrink-0 items-center justify-center rounded-md bg-muted text-muted-foreground">
      <Icon name="lucide:beer" class="h-6 w-6" aria-hidden="true" />
    </span>
    <span class="min-w-0 flex-1">
      <span class="block truncate font-medium" :class="{ 'text-muted-foreground': !entry.drink_name }">{{ name }}</span>
      <span v-if="from" class="block truncate text-sm text-muted-foreground">{{ from }}</span>
      <span v-if="flavours" class="block truncate text-sm text-muted-foreground">{{ flavours }}</span>
    </span>
    <span class="flex shrink-0 flex-col items-end gap-1 text-sm">
      <span v-if="entry.rating !== null" class="font-semibold tabular-nums">{{ entry.rating }}</span>
      <Icon v-if="again" :name="again.icon" class="h-4 w-4" :aria-label="`Again: ${again.label}`" role="img" />
      <Icon
        v-if="entry.problem"
        name="lucide:circle-alert"
        class="h-4 w-4 text-destructive"
        aria-label="Not uploaded: open it to see why"
        role="img"
        data-testid="journal-card-problem"
      />
      <Icon
        v-else-if="entry.waiting"
        name="lucide:cloud-upload"
        class="h-4 w-4 text-muted-foreground"
        aria-label="Waits on this phone"
        role="img"
        data-testid="journal-card-waiting"
      />
    </span>
  </button>
</template>
