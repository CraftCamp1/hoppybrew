<script setup lang="ts">
/**
 * How a drink gets into the journal: one big button that opens the camera, and
 * smaller ones for photos taken before and for writing without a photo.
 *
 * The camera is the phone's own, through a file input: that needs no
 * permission, and works on a plain http address.
 */
import { computed, ref } from 'vue'
import { Icon } from '#components'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { plural } from '@/lib/plural'

const props = defineProps<{
  /** The last drink's place and trip, for the next one there; null when not known. */
  same: { place: string | null; trip: string | null } | null
  /** "Saving photo 2 of 5", while it does. */
  busy: string | null
  disabled?: boolean
}>()
const emit = defineEmits<{
  /** `keep`: with the last drink's place and trip. `each`: a drink for every photo. */
  photos: [files: File[], how: { keep: boolean; each: boolean }]
  write: []
}>()

const camera = ref<HTMLInputElement | null>(null)
const album = ref<HTMLInputElement | null>(null)
const keep = ref(false)
/** Several photos were chosen: of one drink or of as many? */
const asking = ref<File[]>([])

const where = computed(() => [props.same?.place, props.same?.trip].filter(Boolean).join(' · '))
const working = computed(() => props.disabled || !!props.busy)

/** Opens the camera; only from a tap, or the browser refuses. */
function take(same = false) {
  keep.value = same
  camera.value?.click()
}

function chosen(event: Event) {
  const input = event.target as HTMLInputElement
  const files = [...(input.files ?? [])]
  // So choosing the same file again is a change again.
  input.value = ''
  if (files.length > 1) asking.value = files
  else if (files.length) emit('photos', files, { keep: keep.value, each: false })
}

function answer(each: boolean) {
  const files = asking.value
  asking.value = []
  emit('photos', files, { keep: false, each })
}

defineExpose({ take })
</script>

<template>
  <div class="space-y-2" data-testid="journal-add">
    <input ref="camera" type="file" accept="image/*" capture="environment" class="sr-only" tabindex="-1" aria-hidden="true" data-testid="journal-camera" @change="chosen" />
    <input ref="album" type="file" accept="image/*" multiple class="sr-only" tabindex="-1" aria-hidden="true" data-testid="journal-album" @change="chosen" />

    <Button type="button" class="h-20 w-full text-lg sm:max-w-md" :disabled="working" data-testid="journal-take" @click="take()">
      <Icon v-if="busy" name="lucide:loader-circle" class="mr-3 h-7 w-7 animate-spin" aria-hidden="true" />
      <Icon v-else name="lucide:camera" class="mr-3 h-7 w-7" aria-hidden="true" />
      <span aria-live="polite">{{ busy ?? 'Take a photo' }}</span>
    </Button>
    <Button
      v-if="where"
      type="button"
      variant="secondary"
      class="h-auto min-h-12 w-full whitespace-normal py-2 sm:flex sm:max-w-md"
      :disabled="working"
      data-testid="journal-same"
      @click="take(true)"
    >
      <Icon name="lucide:repeat" class="mr-2 h-4 w-4 shrink-0" aria-hidden="true" />
      <span class="min-w-0">
        Next drink, same place
        <span class="block truncate text-xs font-normal text-muted-foreground">{{ where }}</span>
      </span>
    </Button>
    <div class="flex gap-2 sm:max-w-md">
      <Button type="button" variant="outline" class="h-11 flex-1" :disabled="working" data-testid="journal-choose" @click="keep = false; album?.click()">
        <Icon name="lucide:images" class="mr-2 h-4 w-4" aria-hidden="true" />
        Choose photos
      </Button>
      <Button type="button" variant="outline" class="h-11 flex-1" :disabled="disabled" data-testid="journal-write" @click="emit('write')">
        <Icon name="lucide:pencil" class="mr-2 h-4 w-4" aria-hidden="true" />
        No photo
      </Button>
    </div>

    <AlertDialog :open="asking.length > 0" @update:open="(open: boolean) => { if (!open) asking = [] }">
      <AlertDialogContent data-testid="journal-ask">
        <AlertDialogHeader>
          <AlertDialogTitle>{{ plural(asking.length, 'photo') }}: one drink?</AlertDialogTitle>
          <AlertDialogDescription>A bottle and its label are one drink. You can add more photos to a drink later.</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter class="gap-2">
          <AlertDialogCancel class="h-11">Cancel</AlertDialogCancel>
          <Button type="button" variant="outline" class="h-11" data-testid="journal-ask-one" @click="answer(false)">One drink</Button>
          <Button type="button" class="h-11" data-testid="journal-ask-each" @click="answer(true)">A drink each</Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  </div>
</template>
