<script setup lang="ts">
/**
 * Who a recipe or a batch belongs to (#444).
 *
 * One component for all four places the owner appears -- the recipe list and
 * page, the batch list and page -- so "Unassigned" is written once and the
 * four cannot drift into saying different things about the same state.
 *
 * It renders the name, never the id: the API embeds `owner` precisely because
 * `GET /users/` is admin-only (#436) and a brewer cannot look an id up.
 */
import { computed } from 'vue'
import { ownerLabel, UNASSIGNED_OWNER_LABEL } from '~/composables/useOwner'
import type { OwnerRef } from '~/types/owner'

const props = withDefaults(
  defineProps<{
    owner?: OwnerRef | null
    /** Prefix the name with "Owner", for a page where the context is not obvious. */
    showLabel?: boolean
  }>(),
  { owner: null, showLabel: false }
)

const label = computed(() => ownerLabel(props.owner))
// An unowned row is a real state, not an error, so it is muted and italic
// rather than red -- and never blank, which would read as a rendering bug.
const unassigned = computed(() => label.value === UNASSIGNED_OWNER_LABEL)
</script>

<template>
  <span class="inline-flex items-center gap-1.5 text-sm" data-testid="owner-badge">
    <Icon
      name="mdi:account-circle"
      class="w-4 h-4 shrink-0 text-muted-foreground"
      aria-hidden="true"
    />
    <span v-if="showLabel" class="text-muted-foreground">Owner:</span>
    <span :class="unassigned ? 'italic text-muted-foreground' : 'font-medium'">
      {{ label }}
    </span>
  </span>
</template>
