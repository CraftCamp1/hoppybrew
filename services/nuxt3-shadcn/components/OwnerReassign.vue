<script setup lang="ts">
/**
 * Change who a recipe or a batch belongs to. Admins only (#444).
 *
 * Rendered next to the owner on the recipe and batch pages. A brewer never
 * sees it, and the API refuses the call anyway (`require_admin`) -- this only
 * decides what to draw.
 *
 * The account list comes from `GET /users/`, which is admin-only (#436). That
 * is safe here for the same reason the control is: it is only ever mounted
 * for an admin, and it loads the list when the picker is opened rather than
 * on page load, so a recipe page costs no extra request for anybody.
 */
import { computed, ref } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import type { ManagedUser } from '~/composables/useUsers'
import { tx } from '@/lib/translate'

const props = defineProps<{
  /** What is being reassigned, for the button and the heading. */
  kind: 'recipe' | 'batch'
  ownerId?: number | null
  /** Called with the new owner id, or null to un-own. */
  onAssign: (ownerId: number | null) => Promise<void>
}>()

const UNASSIGNED = 'unassigned'

const { listUsers } = useUsers()

const open = ref(false)
const users = ref<ManagedUser[]>([])
const loading = ref(false)
const saving = ref(false)
const selected = ref<string>(UNASSIGNED)

const title = computed(() =>
  props.kind === 'batch' ? tx('Change batch owner') : tx('Change recipe owner')
)

// Reassigning a batch moves its recipe snapshot too, and an admin should know
// that before pressing Save rather than discover it afterwards.
const note = computed(() =>
  props.kind === 'batch'
    ? tx('The batch and its recipe snapshot both move to the new owner.')
    : tx('Only this recipe moves. Batches brewed from it keep their own owner.')
)

const openPicker = async () => {
  open.value = true
  selected.value = props.ownerId ? String(props.ownerId) : UNASSIGNED
  if (users.value.length) return
  loading.value = true
  try {
    // `useApi` answers `{ data, loading, error }`, not the body.
    const { data } = await listUsers()
    users.value = data.value ?? []
  } finally {
    loading.value = false
  }
}

const save = async () => {
  saving.value = true
  try {
    await props.onAssign(
      selected.value === UNASSIGNED ? null : Number(selected.value)
    )
    open.value = false
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="inline-flex items-center">
    <Button
      v-if="!open"
      variant="ghost"
      size="sm"
      class="h-8 px-2 text-xs"
      data-testid="owner-reassign-open"
      @click="openPicker"
    >
      Change
    </Button>

    <div
      v-else
      class="flex flex-col gap-2 sm:flex-row sm:items-center"
      data-testid="owner-reassign-panel"
    >
      <Select v-model="selected" :disabled="loading || saving">
        <SelectTrigger class="h-11 sm:h-9 min-w-[12rem]" :aria-label="title">
          <SelectValue :placeholder="loading ? 'Loading...' : 'Choose an owner'" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem :value="UNASSIGNED">Unassigned</SelectItem>
          <SelectItem v-for="u in users" :key="u.id" :value="String(u.id)">
            {{ u.full_name }} ({{ u.username }})
          </SelectItem>
        </SelectContent>
      </Select>

      <div class="flex gap-2">
        <Button
          size="sm"
          class="h-11 sm:h-9"
          :disabled="saving"
          data-testid="owner-reassign-save"
          @click="save"
        >
          {{ saving ? 'Saving...' : 'Save' }}
        </Button>
        <Button
          variant="ghost"
          size="sm"
          class="h-11 sm:h-9"
          :disabled="saving"
          @click="open = false"
        >
          Cancel
        </Button>
      </div>
    </div>
  </div>

  <p v-if="open" class="mt-1 text-xs text-muted-foreground">{{ note }}</p>
</template>
