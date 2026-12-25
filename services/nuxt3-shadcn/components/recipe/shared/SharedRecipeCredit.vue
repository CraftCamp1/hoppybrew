<script setup lang="ts">
/**
 * Who a shared recipe is by, under which licence, and where it is published
 * (docs/shared-recipes.md). The same card on a shared recipe and on a copy of
 * one: the licence asks for the credit, so it stays on the copy however much
 * of it is edited.
 */
import { computed, ref } from 'vue'
import RateRecipeDialog from '@/components/recipe/shared/RateRecipeDialog.vue'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { formatDate } from '@/lib/dates'
import { ratingFormUrl, sharedLicence, webAddress } from '@/lib/sharedRecipe'
import type { SharedRecipeSource } from '@/types/sharedRecipe'

const props = defineProps<{
  source: SharedRecipeSource
  /** The card is on a copy: it says of what, and since when. */
  copy?: boolean
  /** Name the style it was written for: the copy has none of its own. */
  showStyle?: boolean
}>()

const licence = computed(() => sharedLicence(props.source.licence))
const link = computed(() => webAddress(props.source.url))
const origin = computed(() => props.source.based_on ?? null)
const originLink = computed(() => webAddress(origin.value?.url))
// Your own copy is what you brew, so that is where you look for "Rate it". On
// the shared recipe's page the ratings have a card of their own.
const rating = ref(false)
const canRate = computed(() => !!props.copy && !!ratingFormUrl(props.source.url, { score: 5 }))
const linkClass =
  'underline underline-offset-2 hover:text-primary pointer-coarse:inline-flex pointer-coarse:min-h-10 pointer-coarse:items-center'
</script>

<template>
  <Card data-testid="shared-recipe-credit">
    <CardHeader class="flex-row flex-wrap items-center justify-between gap-3 space-y-0">
      <CardTitle class="flex items-center gap-2">
        <Icon name="lucide:users" class="h-5 w-5 text-stage-conditioning" aria-hidden="true" />
        {{ copy ? 'From the shared recipes' : 'About this recipe' }}
      </CardTitle>
      <Button v-if="canRate" variant="outline" size="sm" class="px-4 pointer-coarse:h-10" data-testid="rate-it" @click="rating = true">
        Rate it
      </Button>
    </CardHeader>
    <CardContent class="space-y-4">
      <p v-if="source.description" class="max-w-prose whitespace-pre-line break-words text-sm">
        {{ source.description }}
      </p>
      <dl class="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
        <div v-if="copy && source.name">
          <dt class="text-muted-foreground">Copied from</dt>
          <dd class="break-words font-medium">{{ source.name }}</dd>
        </div>
        <div v-if="source.author">
          <dt class="text-muted-foreground">Written by</dt>
          <dd class="break-words font-medium" data-testid="shared-recipe-author">{{ source.author }}</dd>
        </div>
        <div v-if="licence">
          <dt class="text-muted-foreground">Licence</dt>
          <dd class="font-medium" data-testid="shared-recipe-licence">
            <a
              v-if="licence.url" :href="licence.url" target="_blank" rel="noopener noreferrer license"
              :class="linkClass">{{ licence.label }}</a>
            <template v-else>{{ licence.label }}</template>
          </dd>
        </div>
        <div v-if="copy && source.copied_on">
          <dt class="text-muted-foreground">Copied on</dt>
          <dd class="font-medium">{{ formatDate(source.copied_on) }}</dd>
        </div>
        <div v-if="showStyle && source.style">
          <dt class="text-muted-foreground">Written for the style</dt>
          <dd class="break-words font-medium">
            {{ source.style.name }}<template v-if="source.style.guide"> ({{ source.style.guide }})</template>
          </dd>
        </div>
        <div v-if="link">
          <dt class="text-muted-foreground">Source</dt>
          <dd class="font-medium">
            <a
              :href="link" target="_blank" rel="noopener noreferrer" :class="linkClass"
              data-testid="shared-recipe-link">See it on the web</a>
          </dd>
        </div>
      </dl>
      <p v-if="origin" class="text-sm text-muted-foreground" data-testid="shared-recipe-origin">
        Based on
        <a
          v-if="originLink" :href="originLink" target="_blank" rel="noopener noreferrer"
          :class="linkClass">{{ origin.name }}</a>
        <template v-else>{{ origin.name }}</template>
        by {{ origin.author }} ({{ sharedLicence(origin.licence)?.label }}), and changed.
      </p>
      <div v-if="source.tags?.length" class="flex flex-wrap gap-1.5">
        <Badge v-for="tag in source.tags" :key="tag" variant="secondary" class="text-xs">{{ tag }}</Badge>
      </div>
    </CardContent>
    <RateRecipeDialog v-if="canRate" v-model:open="rating" :url="link!" :name="source.name || 'this recipe'" />
  </Card>
</template>
