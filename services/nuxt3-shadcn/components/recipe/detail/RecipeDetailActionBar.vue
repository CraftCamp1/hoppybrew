<script setup lang="ts">
/**
 * The recipe page's top bar: back to the list, Cancel / Save while editing,
 * and otherwise the actions menu. Extracted from pages/recipes/[id]/index.vue
 * (#66); the page holds the mode and runs the actions.
 */
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

defineProps<{
  isEditMode: boolean
  isSnapshot: boolean
  /**
   * May this user change the recipe? A viewer may not (#638): the API
   * refuses every action in the menu, so there is no menu.
   */
  canWrite: boolean
  /**
   * Why a batch cannot be started from this recipe, or '' when it can. A
   * beverage type whose batch screens do not exist yet says so here
   * (`brewHint` in lib/beverageTypes.ts); "Start Batch" is then disabled
   * with this beside it.
   */
  brewBlockedHint?: string
  /** Can it be converted to what the shops sell? Beer only. */
  canMakeMine?: boolean
}>()
const emit = defineEmits<{
  'toggle-mode': []
  save: []
  'start-batch': []
  'make-mine': []
  clone: []
  scale: []
  share: []
  delete: []
}>()
</script>

<template>
  <div
    class="flex flex-row justify-between items-center gap-4 bg-card rounded-lg border border-border p-4">
    <div class="flex items-center gap-2 min-w-0">
      <nuxt-link
to="/recipes"
        class="text-muted-foreground hover:text-foreground flex items-center transition-colors pointer-coarse:min-h-10">
        <Icon name="lucide:chevron-left" class="h-4 w-4 mr-1" />
        Back to Recipes
      </nuxt-link>
    </div>

    <div class="flex items-center gap-2 shrink-0">
      <!-- EDIT MODE: explicit Cancel / Save controls stay visible -->
      <template v-if="isEditMode">
        <Button variant="outline" size="sm" @click="emit('toggle-mode')">
          <Icon name="lucide:x" class="h-4 w-4 mr-2" />
          Cancel
        </Button>
        <Button size="sm" class="bg-primary hover:bg-primary/90" @click="emit('save')">
          <Icon name="lucide:save" class="h-4 w-4 mr-2" />
          Save
        </Button>
      </template>

      <!-- VIEW MODE: Edit, then the other actions in a three-dot menu,
           for a brewer or an admin only: each of them writes (#638) -->
      <template v-else-if="canWrite">
        <Button
          v-if="!isSnapshot" variant="outline" size="sm"
          data-testid="edit-recipe-action" @click="emit('toggle-mode')">
          <Icon name="lucide:edit" class="h-4 w-4 mr-2" />
          Edit
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger as-child>
            <Button
              variant="ghost" size="icon" title="Recipe actions" aria-label="Recipe actions"
              data-testid="recipe-actions-menu">
              <Icon name="mdi:dots-vertical" class="h-5 w-5" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" class="w-56">
            <DropdownMenuLabel>Recipe Actions</DropdownMenuLabel>
            <DropdownMenuSeparator />
            <!-- A snapshot is brewed already; a new batch starts from the
                 recipe it came from, linked in the banner (#552). -->
            <template v-if="!isSnapshot">
              <DropdownMenuItem
                v-if="!brewBlockedHint" data-testid="start-batch-action" @click="emit('start-batch')">
                <Icon name="lucide:play" class="mr-2 h-4 w-4" />
                Start Batch
              </DropdownMenuItem>
              <DropdownMenuItem v-else disabled data-testid="start-batch-blocked" class="items-start">
                <Icon name="lucide:play" class="mr-2 mt-0.5 h-4 w-4 shrink-0" />
                <span>
                  Start Batch
                  <span class="block text-xs text-muted-foreground">{{ brewBlockedHint }}</span>
                </span>
              </DropdownMenuItem>
              <DropdownMenuSeparator />
            </template>
            <DropdownMenuItem v-if="canMakeMine && !isSnapshot" data-testid="make-mine-action" @click="emit('make-mine')">
              <Icon name="lucide:wand-sparkles" class="mr-2 h-4 w-4" />
              Make it mine
            </DropdownMenuItem>
            <DropdownMenuItem data-testid="clone-recipe-action" @click="emit('clone')">
              <Icon name="lucide:copy" class="mr-2 h-4 w-4" />
              Clone
            </DropdownMenuItem>
            <DropdownMenuItem data-testid="scale-recipe-action" @click="emit('scale')">
              <Icon name="lucide:scaling" class="mr-2 h-4 w-4" />
              Scale to another batch size
            </DropdownMenuItem>
            <!-- Opens the preview of what would be public; it sends nothing.
                 A snapshot is a batch's record, shared as the recipe it came
                 from. -->
            <DropdownMenuItem v-if="!isSnapshot" data-testid="share-recipe-action" @click="emit('share')">
              <Icon name="lucide:share-2" class="mr-2 h-4 w-4" />
              Share
            </DropdownMenuItem>
            <!-- A snapshot goes when its batch is deleted, not before. -->
            <template v-if="!isSnapshot">
              <DropdownMenuSeparator />
              <DropdownMenuItem
                data-testid="delete-recipe-action"
                class="text-destructive focus:text-destructive"
                @click="emit('delete')"
              >
                <Icon name="lucide:trash-2" class="mr-2 h-4 w-4" />
                Delete
              </DropdownMenuItem>
            </template>
          </DropdownMenuContent>
        </DropdownMenu>
      </template>
    </div>
  </div>
</template>
