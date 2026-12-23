<script setup lang="ts">
/**
 * The small picture of a journal photo: from this phone while it waits there,
 * and from the server once it is uploaded. Without a connection the second
 * kind cannot be shown; an icon stands there instead.
 */
import { onBeforeUnmount, ref, watch } from 'vue'
import { Icon } from '#components'
import { useJournal } from '@/composables/useJournal'
import type { JournalPhoto } from '@/lib/journal/entries'

const props = defineProps<{ photo: JournalPhoto; alt: string }>()

const { buildUrl } = useApiConfig()
const source = ref('')
const failed = ref(false)
let local: string | null = null

function forget() {
  if (local) URL.revokeObjectURL(local)
  local = null
}

watch(
  () => [props.photo.id, !!props.photo.thumb],
  () => {
    forget()
    failed.value = false
    const { thumb, id } = props.photo
    if (thumb) local = URL.createObjectURL(new Blob([thumb], { type: 'image/jpeg' }))
    source.value = local ?? buildUrl(`/journal/photos/${id}/thumb`)
  },
  { immediate: true }
)
onBeforeUnmount(forget)

// The connection is back: look again.
const { lastEnd } = useJournal()
watch(lastEnd, (end) => {
  if (end === 'done') failed.value = false
})
</script>

<template>
  <span class="flex items-center justify-center overflow-hidden bg-muted text-muted-foreground">
    <Icon v-if="failed" name="lucide:image" class="h-6 w-6" :aria-label="alt" />
    <img v-else :src="source" :alt="alt" loading="lazy" decoding="async" class="h-full w-full object-cover" @error="failed = true" />
  </span>
</template>
