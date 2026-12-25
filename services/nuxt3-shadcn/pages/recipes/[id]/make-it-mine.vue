<script setup lang="ts">
/**
 * Make it mine (docs/make-it-mine.md): one recipe, scaled to your size, with
 * ingredients your shops sell, next to the original in taste and figures, and
 * saved as your own recipe with its shopping list.
 *
 * Everything is worked out in `useMakeItMine`. Nothing is saved or ordered
 * until the button at the end.
 */
import { computed, defineAsyncComponent, onMounted, ref } from 'vue'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import MineFigures from '@/components/makeItMine/MineFigures.vue'
import MineIngredient from '@/components/makeItMine/MineIngredient.vue'
import MineShops from '@/components/makeItMine/MineShops.vue'
import { useAiChat, useAiPage } from '@/composables/useAiChat'
import { typedQuantity } from '@/composables/batchStockList'
import { calendarDay } from '@/composables/calendarDay'
import { recipeStartBatchBody } from '@/composables/recipeDetail'
import { useEquipment } from '@/composables/useEquipment'
import { MOST_LITRES, useMakeItMine } from '@/composables/useMakeItMine'
import { useToast } from '@/composables/useToast'
import { errorMessage } from '@/lib/errors'
import { tooMuch } from '@/lib/makeItMine/words'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

const FlavourComparison = defineAsyncComponent(() => import('@/components/flavour/FlavourComparison.vue'))

definePageMeta({ layout: 'default' })

const route = useRoute()
const router = useRouter()
const toast = useToast()
const recipeId = String(route.params.id)
const mine = useMakeItMine(recipeId)
const { plan, loading, error, choices, resolved, beers, shopping, saving, saved, saveError } = mine

const recipe = computed(() => plan.value?.recipe ?? null)
const size = computed(() => Number(recipe.value?.batch_size ?? 0))
const sizes = computed(() => [...new Set([size.value, 20, 25, 50])].filter((litres) => litres > 0).sort((a, b) => a - b))
const step = (by: number) => mine.setLitres(Math.max(1, Math.round(choices.litres) + by))
function typeLitres(event: Event) {
  const box = event.target as HTMLInputElement
  const typed = typedQuantity(box.value)
  if (typed && typed <= MOST_LITRES) mine.setLitres(typed)
  box.value = String(choices.litres)
}
const warnings = computed(() => tooMuch(resolved.value))
const hasStock = computed(() => Object.values(plan.value?.groups ?? {}).some((group) => group.stock.length))
const usesShelf = computed(() => Object.values(choices.needs).some((choice) => choice.shelf))

// --- The AI, when there is one ------------------------------------------------------

useAiPage(() => (recipe.value ? { kind: 'recipe', id: Number(recipeId), name: recipe.value.name, beverageType: 'beer' } : null))
const ai = useAiChat()
/** Written, not sent: the brewer adds what matters to them first. */
function askAi() {
  ai.newChat()
  ai.draft.value = tx('Convert this recipe to {0} litres with what I can buy. Keep the taste as close as you can.', [choices.litres])
  ai.open.value = true
}

// --- Saving -----------------------------------------------------------------------

const { loaded: userLoaded, readOnly, load: loadCurrentUser } = useCurrentUser()
const canSave = computed(() => userLoaded.value && !readOnly.value)
const name = ref('')
const equipment = ref<{ id: number; name: string }[]>([])
const equipmentId = ref<number | null>(null)
const { listEquipment } = useEquipment()

async function load() {
  await mine.load()
  if (!recipe.value) return
  name.value = `My ${recipe.value.name}`.slice(0, 200)
  equipmentId.value = recipe.value.equipment_id ?? null
}

const { startBatch } = useBatches()
const planning = ref(false)
async function planBrew() {
  const own = saved.value?.recipe
  if (!own || planning.value) return
  planning.value = true
  try {
    const batch = await startBatch(recipeStartBatchBody(own, String(own.id), calendarDay(new Date())!))
    await router.push(`/batches/${batch.id}`)
  } catch (e) {
    toast.error(errorMessage(e, tx('The brew could not be planned.')))
  }
  planning.value = false
}

useHead({ title: computed(() => (recipe.value ? tx('Make it mine: {0}', [recipe.value.name]) : tx('Make it mine'))) })
onMounted(() =>
  Promise.all([
    load(),
    loadCurrentUser(),
    // Without the list the recipe keeps the equipment it had.
    listEquipment<{ id: number; name: string }>().then((list) => { equipment.value = list }).catch(() => {}),
  ])
)
</script>

<template>
  <div class="w-full space-y-6 py-6" data-testid="make-it-mine">
    <NuxtLink :to="`/recipes/${recipeId}`" class="inline-flex items-center text-muted-foreground transition-colors hover:text-foreground pointer-coarse:min-h-10">
      <Icon name="lucide:chevron-left" class="mr-1 h-4 w-4" aria-hidden="true" />
      Back to the recipe
    </NuxtLink>

    <div v-if="loading && !plan" role="status" class="flex items-center justify-center gap-3 py-12 text-muted-foreground">
      <Icon name="lucide:loader-2" class="h-6 w-6 animate-spin" aria-hidden="true" />
      Looking through your shops…
    </div>
    <Alert v-else-if="error" variant="destructive" data-testid="make-it-mine-error">
      <Icon name="lucide:alert-circle" class="h-4 w-4" aria-hidden="true" />
      <AlertTitle>This recipe cannot be made yours</AlertTitle>
      <AlertDescription>{{ error }}</AlertDescription>
      <Button variant="outline" size="sm" class="mt-3" @click="load">Try again</Button>
    </Alert>

    <template v-else-if="plan && recipe">
      <header class="space-y-4">
        <div>
          <h1 class="break-words text-3xl font-bold tracking-tight">Make it mine</h1>
          <p class="text-muted-foreground">{{ recipe.name }}, in your size and with what your shops sell.</p>
        </div>
        <MineFigures :mine="mine" />
      </header>

      <Card>
        <CardHeader><CardTitle>How much do you want to brew?</CardTitle></CardHeader>
        <CardContent class="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="icon" aria-label="One litre less" @click="step(-1)"><Icon name="lucide:minus" class="h-4 w-4" aria-hidden="true" /></Button>
          <Input
            :model-value="String(choices.litres)"
            type="text"
            inputmode="decimal"
            autocomplete="off"
            class="h-10 w-20 text-center text-lg font-semibold"
            aria-label="Litres"
            data-testid="litres"
            @change="typeLitres"
          />
          <Button variant="outline" size="icon" aria-label="One litre more" @click="step(1)"><Icon name="lucide:plus" class="h-4 w-4" aria-hidden="true" /></Button>
          <span class="mr-3">litres</span>
          <Button v-for="litres in sizes" :key="litres" :variant="litres === choices.litres ? 'default' : 'outline'" :aria-pressed="litres === choices.litres" @click="mine.setLitres(litres)">
            {{ litres }}{{ litres === size ? ', the original' : '' }}
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>What goes in it?</CardTitle>
          <p class="text-sm text-muted-foreground">You buy the full amount, unless you take some from your shelf.</p>
          <div v-if="hasStock || ai.enabled.value" class="flex flex-wrap gap-2 pt-1">
            <Button v-if="hasStock" variant="outline" size="sm" data-testid="use-shelf" @click="mine.useShelf()">Use my shelf where I can</Button>
            <Button v-if="usesShelf" variant="outline" size="sm" @click="mine.buyEverything()">Buy everything</Button>
            <Button v-if="ai.enabled.value" variant="outline" size="sm" data-testid="ask-ai" @click="askAi">Ask the AI for ideas</Button>
          </div>
        </CardHeader>
        <CardContent>
          <ul class="divide-y">
            <MineIngredient v-for="line in resolved" :key="line.need.id" :line="line" :mine="mine" />
          </ul>
          <p v-for="warning in warnings" :key="warning" class="mt-3 flex items-start gap-2 text-sm text-warn">
            <Icon name="lucide:triangle-alert" class="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            {{ warning }}
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Will it taste like the original?</CardTitle></CardHeader>
        <CardContent><FlavourComparison v-if="beers" :original="beers.original" :yours="beers.yours" /></CardContent>
      </Card>

      <section class="space-y-4">
        <h2 class="text-xl font-semibold">Where do you buy it?</h2>
        <MineShops :mine="mine" />
      </section>

      <Card v-if="saved" class="border-good" data-testid="mine-saved">
        <CardHeader><CardTitle>{{ saved.recipe.name }} is yours</CardTitle></CardHeader>
        <CardContent class="space-y-4">
          <p>
            It is in your recipes, with a link to the original.
            {{ saved.shopping_rows ? `${plural(saved.shopping_rows, 'line')} went on your shopping list. Nothing is ordered yet.` : 'There is nothing to buy.' }}
          </p>
          <div class="flex flex-wrap gap-2">
            <Button :disabled="planning" data-testid="plan-brew" @click="planBrew">{{ planning ? 'Planning…' : 'Plan the brew' }}</Button>
            <Button v-if="saved.shopping_rows" as-child variant="outline"><NuxtLink to="/inventory/shopping-list">Open the shopping list</NuxtLink></Button>
            <Button as-child variant="outline"><NuxtLink :to="`/recipes/${saved.recipe.id}`">Open the recipe</NuxtLink></Button>
          </div>
        </CardContent>
      </Card>
      <Card v-else-if="canSave">
        <CardHeader>
          <CardTitle>Save it as your own</CardTitle>
          <p class="text-sm text-muted-foreground">The original stays as it is.</p>
        </CardHeader>
        <CardContent>
          <form class="flex flex-wrap items-end gap-3" @submit.prevent="mine.save(name, equipmentId)">
            <label class="min-w-0 flex-[2_1_16rem] text-sm">
              <span class="mb-1 block text-muted-foreground">Name</span>
              <Input v-model="name" maxlength="200" class="h-10" data-testid="mine-name" />
            </label>
            <label v-if="equipment.length" class="min-w-0 flex-[1_1_12rem] text-sm">
              <span class="mb-1 block text-muted-foreground">Brewed on</span>
              <select v-model="equipmentId" class="h-10 w-full rounded-md border border-input bg-card px-2 text-sm dark:bg-secondary">
                <option :value="null">Not chosen</option>
                <option v-for="kit in equipment" :key="kit.id" :value="kit.id">{{ kit.name }}</option>
              </select>
            </label>
            <Button type="submit" :disabled="saving || !name.trim()" data-testid="mine-save">
              {{ saving ? 'Saving…' : shopping.length ? 'Save and fill the shopping list' : 'Save' }}
            </Button>
          </form>
          <p v-if="saveError" class="mt-3 text-sm text-destructive" role="alert">{{ saveError }}</p>
        </CardContent>
      </Card>
      <p v-else-if="userLoaded" class="text-sm text-muted-foreground">Your account can look but not save.</p>
    </template>
  </div>
</template>
