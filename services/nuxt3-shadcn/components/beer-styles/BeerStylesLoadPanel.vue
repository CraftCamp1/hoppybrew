<script setup lang="ts">
/**
 * What the style list shows under "No styles yet": how styles get into
 * HoppyBrew, and the Load styles button.
 *
 * HoppyBrew ships no style descriptions; the beer styles are downloaded on
 * request by the same refresh the actions menu has always had (#46), so a
 * fresh install starts with none. The same button adds the BJCP cider and
 * perry styles, whose numbers come with HoppyBrew (no text, a link to each
 * style on bjcp.org), so those load on a server without internet as well. Before this, the only way in was "Refresh from Source"
 * behind the ⋮ menu. Writers get the button; a viewer, whom the API refuses
 * the refresh anyway, gets the explanation and who can do it. A failed run is
 * explained in words a brewer can act on (`beerStyleLoadError`), most often a
 * server without internet access.
 */
import { computed } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { beerStyleLoadError, type BeerStyleRefreshRun } from '@/composables/beerStyleList'

const props = defineProps<{
  /** May this user start the download (a brewer or an admin, or auth off)? */
  canLoad: boolean
  /** A download is queued or running. */
  inProgress: boolean
  /** The last refresh run, for its error. */
  run: BeerStyleRefreshRun | null
}>()
const emit = defineEmits<{ load: [] }>()

const error = computed(() => (props.inProgress ? null : beerStyleLoadError(props.run)))
</script>

<template>
  <div class="flex w-full flex-col items-center gap-4" data-testid="beer-styles-load-panel">
    <p class="mx-auto max-w-md text-sm text-muted-foreground">
      <span class="font-medium text-foreground">Load styles</span> downloads the current Brewers
      Association beer style guidelines (about 170 styles) from worldbeercup.org. The HoppyBrew
      server needs internet access for this; it takes a few seconds.
    </p>
    <p class="mx-auto max-w-md text-sm text-muted-foreground" data-testid="beer-styles-load-cider">
      It also adds the 16 cider and perry styles of the BJCP 2025 guidelines: their OG, FG and ABV
      ranges, each with a link to the full description on bjcp.org. These need no internet access.
    </p>

    <Button
      v-if="canLoad"
      size="lg"
      :disabled="inProgress"
      data-testid="beer-styles-load"
      @click="emit('load')"
    >
      <Icon
        :name="inProgress ? 'lucide:loader-2' : 'lucide:download'"
        :class="['mr-2 h-4 w-4', inProgress ? 'animate-spin' : '']"
        aria-hidden="true"
      />
      {{ inProgress ? 'Loading styles…' : 'Load styles' }}
    </Button>
    <p v-else class="text-sm text-muted-foreground" data-testid="beer-styles-load-viewer">
      A brewer or an administrator can load them.
    </p>

    <Alert v-if="error" variant="destructive" class="max-w-md text-left" role="alert" data-testid="beer-styles-load-error">
      <Icon name="lucide:alert-circle" class="h-4 w-4" aria-hidden="true" />
      <AlertDescription>{{ error }}</AlertDescription>
    </Alert>

    <p v-if="canLoad" class="text-xs text-muted-foreground">
      Have your own list? Import a CSV from the
      <Icon name="mdi:dots-vertical" class="inline h-3 w-3 align-[-2px]" aria-label="actions" /> menu above.
    </p>
  </div>
</template>
