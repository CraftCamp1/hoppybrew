<script setup lang="ts">
/**
 * The control room: what is happening in the brewery, and what needs the brewer.
 *
 * Rebuilt on 7 Dec 2026, the evening a batch was pitched into two FermZillas.
 * The old page counted recipes and stock items and listed
 * recent batches, archived ones included; it could not say whether the beer was
 * on plan or a sensor was down. Top to bottom it now answers, in order of
 * urgency:
 *
 * 1. **Needs attention** -- only when something does (each line links to the fix);
 * 2. **Live vessels** -- one tile per hydrometer on an ongoing batch;
 * 3. **Next up** and **In progress** -- the next 14 days, and the pipeline;
 * 4. **Key figures** -- year to date, next ready, hitting the plan, stock;
 * 5. **System health** -- sensors, phone alerts, version.
 *
 * A new install (no batch yet, a few recipes at most) gets a **Getting
 * started** card above all of it, for a brewer or an admin until they hide it
 * (`lib/gettingStarted.ts`), and is welcomed rather than welcomed back.
 *
 * Ongoing batches only (the owner's rule): complete and archived batches stay
 * on the Batches page. One request, `GET /dashboard/summary`, refreshed every
 * five minutes -- the iSpindels report every fifteen.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { formatTime } from '@/lib/dates'
import AttentionList from '@/components/dashboard/AttentionList.vue'
import VesselTile from '@/components/dashboard/VesselTile.vue'
import UpcomingStrip from '@/components/dashboard/UpcomingStrip.vue'
import PipelineBoard from '@/components/dashboard/PipelineBoard.vue'
import KeyFigures from '@/components/dashboard/KeyFigures.vue'
import SystemHealthFooter from '@/components/dashboard/SystemHealthFooter.vue'
import GettingStartedCard from '@/components/dashboard/GettingStartedCard.vue'
import {
  dismissGettingStarted,
  isGettingStartedDismissed,
  isNewInstall,
} from '@/lib/gettingStarted'
import {
  useDashboardSummary,
  type DashboardSummary,
} from '~/composables/useDashboardSummary'
import { tx } from '@/lib/translate'

const REFRESH_MS = 5 * 60 * 1000

const { fetchSummary } = useDashboardSummary()
const router = useRouter()
// Whether the app-wide banner (#433) is already saying why the API is silent.
const apiNotice = useApiNotice()

const summary = ref<DashboardSummary | null>(null)
/**
 * A vessel's colour slot: its rank by device id among its batch's vessels --
 * the same rule the fermentation chart uses (`sourceColors`), so FermZilla A
 * is the same colour on the dashboard as on its batch page.
 */
function vesselColorIndex(vessel: { device_id: number; batch_id: number }): number {
  const ids = (summary.value?.vessels ?? [])
    .filter((v: { batch_id: number }) => v.batch_id === vessel.batch_id)
    .map((v: { device_id: number }) => v.device_id)
    .sort((a: number, b: number) => a - b)
  return Math.max(0, ids.indexOf(vessel.device_id))
}
const loading = ref(true)
const refreshing = ref(false)
const error = ref<string | null>(null)
let timer: ReturnType<typeof setInterval> | null = null

definePageMeta({
  layout: 'default',
})

const isEmptyInstall = computed(
  () =>
    !!summary.value &&
    summary.value.counts.recipes === 0 &&
    summary.value.counts.batches === 0
)

// The Getting started card: writers only (a viewer can do none of its steps),
// on a new install, until hidden. Hidden is kept per account in this browser.
const { user, loaded: userLoaded, readOnly, load: loadCurrentUser } = useCurrentUser()
const newInstall = computed(() => isNewInstall(summary.value?.counts))
const account = computed(() => user.value?.id ?? null)
const gettingStartedHidden = ref(false)
watch(
  account,
  (id) => {
    gettingStartedHidden.value = isGettingStartedDismissed(id)
  },
  { immediate: true }
)
const showGettingStarted = computed(
  () => newInstall.value && userLoaded.value && !readOnly.value && !gettingStartedHidden.value
)
// The Brewfather prompt is step 3 of the card; on its own only once the card
// is hidden, and only for someone who can import.
const showBrewfatherPrompt = computed(
  () => isEmptyInstall.value && userLoaded.value && !readOnly.value && !showGettingStarted.value
)
function hideGettingStarted() {
  dismissGettingStarted(account.value)
  gettingStartedHidden.value = true
}

const welcome = computed(() =>
  newInstall.value ? tx('Welcome to HoppyBrew!') : tx('Welcome back to HoppyBrew!')
)

// The app's one time format, in the browser's locale (lib/dates).
const updatedAt = computed(() =>
  summary.value ? formatTime(summary.value.generated_at) : null
)

async function load(initial = false) {
  if (initial) loading.value = true
  else refreshing.value = true
  try {
    summary.value = await fetchSummary()
    error.value = null
  } catch (e) {
    // When the app-wide notice is already explaining this (an expired
    // Cloudflare Access sign-in, or the server being unreachable -- #433), say
    // nothing here. This line is where "NetworkError when attempting to fetch
    // resource." reached the user: the browser's wording for a `fetch` that was
    // not allowed to follow Access's cross-origin redirect, printed as though
    // it were a dashboard problem. The banner names the cause and offers the
    // cure; repeating it in the page would only say it twice.
    //
    // A failed *refresh* keeps the last good summary on screen: five-minute-old
    // numbers are better than a blank control room.
    if (!summary.value) {
      error.value = apiNotice.showing.value
        ? null
        : e instanceof Error
          ? e.message
          : tx('Failed to load dashboard data')
    }
    console.error('Dashboard load error:', e)
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

onMounted(() => {
  // Cached after the route guard's first call; the card waits for it.
  loadCurrentUser()
  load(true)
  timer = setInterval(() => load(false), REFRESH_MS)
})

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
</script>

<template>
  <div class="grid w-full gap-ha-md">
    <!-- Header -->
    <header class="flex flex-col gap-4 sm:flex-row sm:items-start justify-between">
      <div class="grow">
        <!-- Invisible, not absent, until the summary says which: no jump. -->
        <p
          class="text-ha-sm text-muted-foreground"
          :class="{ invisible: !summary }"
          data-testid="dashboard-welcome"
        >
          {{ welcome }}
        </p>
        <h1 class="text-ha-2xl font-bold">Brewery control room</h1>
      </div>
      <div v-if="summary" class="flex items-center gap-2 text-xs text-muted-foreground">
        <span>Updated {{ updatedAt }}</span>
        <Button
          variant="outline"
          size="sm"
          :disabled="refreshing"
          data-testid="dashboard-refresh"
          @click="load(false)"
        >
          <Icon name="mdi:refresh" class="mr-1 h-4 w-4" :class="refreshing ? 'animate-spin' : ''" />
          Refresh
        </Button>
      </div>
    </header>

    <!-- Loading State -->
    <div v-if="loading" class="text-center py-12">
      <p class="text-muted-foreground">Loading dashboard...</p>
    </div>

    <!-- Error State -->
    <div v-else-if="error" class="text-center py-12">
      <p class="text-destructive">{{ error }}</p>
    </div>

    <!-- The API is unreachable or the Cloudflare sign-in has expired (#433).
         The banner above already says which and what to do about it, so this
         only explains the empty page. It must not fall through to the figures:
         with nothing loaded, every tile would read 0 litres, 0 batches, and a
         missing value shown as 0 is a lie this app does not tell. -->
    <div
      v-else-if="!summary && apiNotice.showing.value"
      class="text-center py-12"
      data-testid="dashboard-waiting"
    >
      <p class="text-muted-foreground">
        Your recipes and batches will load as soon as HoppyBrew can be reached.
      </p>
    </div>

    <!-- Main Content -->
    <main v-else-if="summary" class="grid w-full gap-ha-md">
      <GettingStartedCard v-if="showGettingStarted" @dismiss="hideGettingStarted" />

      <Card v-if="showBrewfatherPrompt" class="border-primary/30 bg-primary/5">
        <CardHeader>
          <CardTitle>Import Existing Brewfather Data</CardTitle>
          <CardDescription>
            This workspace is empty. Import your Brewfather export to populate recipes, batches, and inventory.
          </CardDescription>
        </CardHeader>
        <CardContent class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p class="text-sm text-muted-foreground">
            Use the JSON file generated by Brewfather’s `Export all` function.
          </p>
          <Button @click="router.push('/imports/brewfather')">
            <Icon name="lucide:file-up" class="mr-2 h-4 w-4" />
            Open Brewfather Import
          </Button>
        </CardContent>
      </Card>

      <!-- 1. Needs attention: only when something does. -->
      <AttentionList v-if="summary.attention.length" :items="summary.attention" />

      <!-- 2. Live vessels -->
      <section v-if="summary.vessels.length" class="grid gap-ha-sm" data-testid="vessels">
        <h2 class="flex items-center gap-ha-sm text-ha-lg font-semibold">
          <Icon name="mdi:flask" class="h-5 w-5 text-stage-fermenting" /> Fermenting now
        </h2>
        <div class="grid gap-ha-sm md:grid-cols-2 xl:grid-cols-3">
          <VesselTile
            v-for="vessel in summary.vessels"
            :key="vessel.device_id"
            :vessel="vessel"
            :color-index="vesselColorIndex(vessel)"
            :now="Date.parse(summary.generated_at)"
          />
        </div>
      </section>

      <!-- 3. Next up + pipeline -->
      <div class="grid gap-ha-md lg:grid-cols-3">
        <UpcomingStrip class="lg:col-span-1" :items="summary.upcoming" />
        <PipelineBoard class="lg:col-span-2" :lanes="summary.pipeline" />
      </div>

      <!-- 4. Key figures -->
      <KeyFigures :figures="summary.figures" />

      <!-- 5. System health -->
      <SystemHealthFooter :system="summary.system" />
    </main>
  </div>
</template>
