<template>
  <Card>
    <CardHeader>
      <CardTitle>Hop Schedule Optimizer</CardTitle>
      <CardDescription>
        Design your hop schedule with IBU contribution visualization and
        substitution suggestions
      </CardDescription>
    </CardHeader>
    <CardContent class="space-y-6">
      <!-- Batch Parameters -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="space-y-2">
          <Label for="batch-size">Batch Size (L)</Label>
          <Input
            id="batch-size"
            v-model.number="batchSize"
            type="number"
            step="0.1"
            min="0"
          />
        </div>
        <div class="space-y-2">
          <Label for="boil-gravity">Boil Gravity</Label>
          <Input
            id="boil-gravity"
            v-model.number="boilGravity"
            type="number"
            step="0.001"
            min="1.000"
          />
        </div>
      </div>

      <!-- Hop Additions -->
      <div class="space-y-4">
        <div class="flex items-center justify-between">
          <h3 class="text-lg font-semibold">Hop Additions</h3>
          <Button size="sm" @click="addHop">
            <Icon name="lucide:plus" class="h-4 w-4 mr-2" />
            Add Hop
          </Button>
        </div>

        <div v-if="hops.length === 0" class="text-center py-8 text-muted-foreground">
          No hop additions yet. Click "Add Hop" to get started.
        </div>

        <div
          v-for="(hop, index) in hops"
          :key="index"
          class="p-4 border rounded-lg space-y-3"
        >
          <div class="flex items-center justify-between">
            <span class="font-medium">Hop Addition {{ index + 1 }}</span>
            <Button variant="ghost" size="sm" @click="removeHop(index)">
              <Icon name="lucide:trash" class="h-4 w-4" />
            </Button>
          </div>

          <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div class="space-y-2">
              <Label :for="`hop-name-${index}`">Hop Variety</Label>
              <Input
                :id="`hop-name-${index}`"
                v-model="hop.name"
                placeholder="e.g., Cascade"
              />
            </div>
            <div class="space-y-2">
              <Label :for="`hop-alpha-${index}`">Alpha Acid %</Label>
              <Input
                :id="`hop-alpha-${index}`"
                v-model.number="hop.alpha_acid"
                type="number"
                step="0.1"
                min="0"
              />
            </div>
            <div class="space-y-2">
              <Label :for="`hop-amount-${index}`">Amount (g)</Label>
              <Input
                :id="`hop-amount-${index}`"
                v-model.number="hop.amount_g"
                type="number"
                step="1"
                min="0"
              />
            </div>
          </div>

          <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div class="space-y-2">
              <Label :for="`hop-time-${index}`">Boil Time (min)</Label>
              <Input
                :id="`hop-time-${index}`"
                v-model.number="hop.time_min"
                type="number"
                step="1"
                min="0"
              />
            </div>
            <div class="space-y-2">
              <Label :for="`hop-type-${index}`">Type</Label>
              <select
                :id="`hop-type-${index}`"
                v-model="hop.type"
                class="flex h-10 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm ring-offset-background"
              >
                <option value="Bittering">Bittering</option>
                <option value="Aroma">Aroma</option>
                <option value="Dual Purpose">Dual Purpose</option>
              </select>
            </div>
            <div class="space-y-2">
              <Label :for="`hop-form-${index}`">Form</Label>
              <select
                :id="`hop-form-${index}`"
                v-model="hop.form"
                class="flex h-10 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm ring-offset-background"
              >
                <option value="Pellet">Pellet</option>
                <option value="Whole">Whole</option>
                <option value="Plug">Plug</option>
              </select>
            </div>
          </div>

          <!-- Substitution Suggestions -->
          <div v-if="hop.name" class="pt-2">
            <Button
              variant="outline"
              size="sm"
              @click="showSubstitutions(hop.name, hop.alpha_acid)"
            >
              <Icon name="lucide:search" class="h-4 w-4 mr-2" />
              Find Substitutions
            </Button>
          </div>
        </div>
      </div>

      <!-- Calculate Button -->
      <div class="flex justify-center">
        <Button
          :disabled="hops.length === 0 || calculating"
          @click="calculateSchedule"
        >
          <Icon name="lucide:calculator" class="h-4 w-4 mr-2" />
          {{ calculating ? 'Calculating...' : 'Calculate Hop Schedule' }}
        </Button>
      </div>

      <!-- Results -->
      <div v-if="results" class="space-y-4 pt-4 border-t">
        <div class="flex items-center justify-between">
          <h3 class="text-lg font-semibold">Results</h3>
          <div class="text-2xl font-bold text-primary">
            {{ results.total_ibu }} IBU
          </div>
        </div>

        <!-- IBU Contribution Chart -->
        <div class="bg-muted rounded-lg p-4">
          <h4 class="text-sm font-semibold mb-3">IBU Contributions</h4>
          <div class="space-y-2">
            <div
              v-for="(contribution, index) in sortedContributions"
              :key="index"
              class="flex items-center gap-3"
            >
              <div class="flex-shrink-0 w-32 text-sm">
                {{ contribution.name }}
              </div>
              <div class="flex-1">
                <div class="h-8 bg-muted rounded-full overflow-hidden">
                  <div
                    class="h-full bg-hop flex items-center px-3"
                    :style="{
                      width: `${(contribution.ibu / results.total_ibu) * 100}%`,
                    }"
                  >
                    <span class="text-xs font-medium text-hop-foreground">
                      {{ contribution.ibu }} IBU
                    </span>
                  </div>
                </div>
              </div>
              <div class="flex-shrink-0 w-24 text-sm text-muted-foreground text-right">
                {{ contribution.utilization }}%
              </div>
            </div>
          </div>
        </div>

        <!-- Detailed Contributions Table -->
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="bg-muted">
              <tr>
                <th class="px-4 py-2 text-left">Hop</th>
                <th class="px-4 py-2 text-center">Time</th>
                <th class="px-4 py-2 text-center">Amount</th>
                <th class="px-4 py-2 text-center">IBU</th>
                <th class="px-4 py-2 text-center">Utilization</th>
                <th class="px-4 py-2 text-center">Type</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(contribution, index) in sortedContributions"
                :key="index"
                class="border-b hover:bg-muted"
              >
                <td class="px-4 py-3 font-medium">{{ contribution.name }}</td>
                <td class="px-4 py-3 text-center">
                  {{ contribution.time_min }} min
                </td>
                <td class="px-4 py-3 text-center">
                  {{ contribution.amount_g }} g
                </td>
                <td class="px-4 py-3 text-center font-semibold">
                  {{ contribution.ibu }}
                </td>
                <td class="px-4 py-3 text-center">
                  {{ contribution.utilization }}%
                </td>
                <td class="px-4 py-3 text-center">
                  <span
                    class="px-2 py-1 rounded-full text-xs"
                    :class="getTypeColor(contribution.type)"
                  >
                    {{ contribution.type }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Substitution Dialog -->
      <Dialog v-model:open="substitutionDialogOpen">
        <DialogContent class="max-w-2xl">
          <DialogHeader>
            <DialogTitle
              >Hop Substitutions for
              {{ currentHopForSubstitution }}</DialogTitle
            >
            <DialogDescription>
              Similar hop varieties that can substitute for
              {{ currentHopForSubstitution }}<template
                v-if="currentAlphaForSubstitution != null"
              >, closest alpha acid to {{ currentAlphaForSubstitution }}%
                first</template>.
              Match is how close the character is.
            </DialogDescription>
          </DialogHeader>

          <div v-if="loadingSubstitutions" class="flex justify-center py-8">
            <div
              class="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"
            ></div>
          </div>

          <div
            v-else-if="substitutions && substitutions.length > 0"
            class="space-y-3"
          >
            <div
              v-for="(sub, index) in substitutions"
              :key="index"
              class="p-4 border rounded-lg hover:bg-muted"
            >
              <div class="flex items-start justify-between">
                <div class="flex-1">
                  <div class="flex items-center gap-2">
                    <h4 class="font-semibold">{{ sub.name }}</h4>
                    <span
                      class="text-xs bg-primary/10 text-primary px-2 py-1 rounded"
                    >
                      {{ sub.alpha_acid_range }} AA
                    </span>
                  </div>
                  <p class="text-sm text-muted-foreground mt-1">
                    {{ sub.characteristics }}
                  </p>
                  <p v-if="sub.origin" class="text-xs text-muted-foreground mt-1">
                    Origin: {{ sub.origin }}
                  </p>
                </div>
                <div class="flex-shrink-0 ml-4">
                  <div class="text-center">
                    <div class="text-2xl font-bold text-primary">
                      {{ sub.similarity_score }}
                    </div>
                    <div class="text-xs text-muted-foreground">Match</div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div v-else class="text-center py-8 text-muted-foreground">
            No substitutions found for this hop variety.
          </div>
        </DialogContent>
      </Dialog>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '~/components/ui/card'
import { Input } from '~/components/ui/input'
import { Label } from '~/components/ui/label'
import { Button } from '~/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '~/components/ui/dialog'
import { useHopSchedule } from '@/composables/useHopSchedule'
import { tx } from '@/lib/translate'

interface HopAddition {
  name: string
  alpha_acid: number
  // Grams since T12 (#401). The endpoint renamed amount_oz to amount_g
  // rather than redefining it, so an ounce cannot be posted as a gram.
  amount_g: number
  time_min: number
  type: string
  form: string
}

interface HopContribution {
  name: string
  time_min: number
  amount_g: number
  ibu: number
  utilization: number
  type?: string
  form?: string
}

interface HopScheduleResponse {
  total_ibu: number
  hop_contributions: HopContribution[]
}

interface HopSubstitution {
  name: string
  alpha_acid_range: string
  similarity_score: number
  characteristics: string
  origin?: string
}

// Litres, like the rest of the app (T12, #401).
const batchSize = ref(20.0)
const boilGravity = ref(1.05)
const hops = ref<HopAddition[]>([])
const calculating = ref(false)
const results = ref<HopScheduleResponse | null>(null)

// Substitution dialog
const substitutionDialogOpen = ref(false)
const currentHopForSubstitution = ref('')
// The backend ranks by closeness to this alpha when it is sent (#542).
const currentAlphaForSubstitution = ref<number | null>(null)
const loadingSubstitutions = ref(false)
const substitutions = ref<HopSubstitution[]>([])

const { calculateHopSchedule, findHopSubstitutions } = useHopSchedule()

const sortedContributions = computed(() => {
  if (!results.value) return []
  return [...results.value.hop_contributions].sort(
    (a, b) => b.time_min - a.time_min
  )
})

function addHop() {
  hops.value.push({
    name: '',
    alpha_acid: 5.0,
    amount_g: 28.0,
    time_min: 60,
    type: 'Bittering',
    form: 'Pellet',
  })
}

function removeHop(index: number) {
  hops.value.splice(index, 1)
  // Clear results when hops change
  results.value = null
}

async function calculateSchedule() {
  if (hops.value.length === 0) return

  calculating.value = true
  try {
    // A refused request and no answer at all get the same alert.
    results.value = await calculateHopSchedule({
      hops: hops.value,
      batch_size_l: batchSize.value,
      boil_gravity: boilGravity.value,
    })
  } catch (error) {
    console.error('Error calculating hop schedule:', error)
    alert(tx('Failed to calculate hop schedule. Please try again.'))
  } finally {
    calculating.value = false
  }
}

async function showSubstitutions(hopName: string, alphaAcid?: number) {
  // An emptied alpha box is '' rather than a number: ask without it (most
  // similar first) instead of sending something the endpoint refuses.
  const alpha =
    typeof alphaAcid === 'number' && Number.isFinite(alphaAcid)
      ? alphaAcid
      : null
  currentHopForSubstitution.value = hopName
  currentAlphaForSubstitution.value = alpha
  substitutionDialogOpen.value = true
  loadingSubstitutions.value = true
  substitutions.value = []

  try {
    const data = await findHopSubstitutions<{ substitutes: HopSubstitution[] }>({
      hop_name: hopName,
      alpha_acid: alpha ?? undefined,
    })
    substitutions.value = data.substitutes
  } catch (error) {
    console.error('Error fetching substitutions:', error)
  } finally {
    loadingSubstitutions.value = false
  }
}

function getTypeColor(type?: string) {
  if (!type) return 'bg-muted text-foreground'

  switch (type.toLowerCase()) {
    case 'bittering':
      return 'bg-stage-brewing/15 text-foreground'
    case 'aroma':
      return 'bg-hop/15 text-foreground'
    case 'dual purpose':
      return 'bg-neutral/15 text-foreground'
    default:
      return 'bg-muted text-foreground'
  }
}
</script>
