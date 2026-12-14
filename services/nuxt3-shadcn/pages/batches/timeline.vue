<script setup lang="ts">
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import type { Batch } from '@/composables/useBatches'

const route = useRoute()
const { batches, loading, error, fetchAll } = useBatches()

const highlightedBatchId = computed(() => {
  const q = route.query.batch
  return Array.isArray(q) ? q[0] ?? null : q ?? null
})

function formatIcsDate(date: Date): string {
  const year = date.getFullYear().toString().padStart(4, '0')
  const month = (date.getMonth() + 1).toString().padStart(2, '0')
  const day = date.getDate().toString().padStart(2, '0')
  return `${year}${month}${day}`
}

function buildAllBatchesIcs(inputBatches: Batch[]): string | null {
  const nowStamp = new Date()
    .toISOString()
    .replace(/[-:]/g, '')
    .replace(/\.\d{3}Z$/, 'Z')

  const lines: string[] = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//HoppyBrew//Batch Schedules//EN',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
  ]

  // Default durations if the batch doesn't provide them.
  const defaultFermentationDays = 14
  const defaultConditioningDays = 14

  for (const batch of inputBatches) {
    const brewDateRaw = batch?.brew_date
    if (!brewDateRaw) continue

    const brewDate = new Date(brewDateRaw)
    if (Number.isNaN(brewDate.getTime())) continue

    const batchName = String(batch?.batch_name || 'Batch')
    const id = batch?.id ?? 'batch'

    const brewStart = new Date(brewDate)
    const brewEnd = new Date(brewDate)
    brewEnd.setDate(brewEnd.getDate() + 1)

    const fermentationEnd = new Date(brewDate)
    fermentationEnd.setDate(fermentationEnd.getDate() + defaultFermentationDays)

    const conditioningEnd = new Date(fermentationEnd)
    conditioningEnd.setDate(
      conditioningEnd.getDate() + defaultConditioningDays
    )

    const uidBase = `hoppybrew-${id}-${formatIcsDate(brewDate)}`

    lines.push(
      'BEGIN:VEVENT',
      `UID:${uidBase}-brewday`,
      `DTSTAMP:${nowStamp}`,
      `DTSTART;VALUE=DATE:${formatIcsDate(brewStart)}`,
      `DTEND;VALUE=DATE:${formatIcsDate(brewEnd)}`,
      `SUMMARY:${batchName} - Brew Day`,
      'END:VEVENT',
      'BEGIN:VEVENT',
      `UID:${uidBase}-fermentation`,
      `DTSTAMP:${nowStamp}`,
      `DTSTART;VALUE=DATE:${formatIcsDate(brewStart)}`,
      `DTEND;VALUE=DATE:${formatIcsDate(fermentationEnd)}`,
      `SUMMARY:${batchName} - Fermentation`,
      'END:VEVENT',
      'BEGIN:VEVENT',
      `UID:${uidBase}-conditioning`,
      `DTSTAMP:${nowStamp}`,
      `DTSTART;VALUE=DATE:${formatIcsDate(fermentationEnd)}`,
      `DTEND;VALUE=DATE:${formatIcsDate(conditioningEnd)}`,
      `SUMMARY:${batchName} - Conditioning`,
      'END:VEVENT',
      'BEGIN:VEVENT',
      `UID:${uidBase}-ready`,
      `DTSTAMP:${nowStamp}`,
      `DTSTART;VALUE=DATE:${formatIcsDate(conditioningEnd)}`,
      `DTEND;VALUE=DATE:${formatIcsDate(
        new Date(conditioningEnd.getTime() + 24 * 60 * 60 * 1000)
      )}`,
      `SUMMARY:${batchName} - Ready to Drink`,
      'END:VEVENT'
    )
  }

  lines.push('END:VCALENDAR')

  return lines.length > 6 ? lines.join('\r\n') : null
}

function downloadAllBatchesIcs(which: 'all' | 'active' | 'completed' = 'all') {
  const source =
    which === 'active'
      ? activeBatches.value
      : which === 'completed'
        ? completedBatches.value
        : batches.value

  const ics = buildAllBatchesIcs(source)
  if (!ics) return

  const blob = new Blob([ics], { type: 'text/calendar;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `hoppybrew_batches_${which}.ics`
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

// Load batches on mount
onMounted(async () => {
  await fetchAll()
})

// Filter batches by status for different views
const activeBatches = computed(() => 
  batches.value.filter(b => !['complete', 'archived'].includes(b.status))
)

const completedBatches = computed(() => 
  batches.value.filter(b => ['complete', 'archived'].includes(b.status))
)
</script>

<template>
  <div class="space-y-6">
    <!-- Header -->
    <header class="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
      <div>
        <h1 class="text-3xl font-bold">Batch Timeline</h1>
        <p class="text-muted-foreground">Visualize your brewing schedule across all batches</p>
      </div>
      <!-- flex-wrap: four buttons are ~650px wide, so on a phone the last two
           ran past the screen and the pane's overflow-x-clip hid them (#180). -->
      <div class="flex flex-wrap gap-3">
        <Button variant="outline" title="Download active batches calendar (.ics)" @click="downloadAllBatchesIcs('active')">
          <Icon name="mdi:calendar-export" class="mr-2 h-4 w-4" />
          Export Calendar (.ics)
        </Button>
        <Button
          as-child
          variant="outline"
          title="Open Google Calendar import/export settings"
        >
          <a
            href="https://calendar.google.com/calendar/u/0/r/settings/importexport"
            target="_blank"
            rel="noreferrer"
          >
            <!-- This asked mdi for a google-calendar glyph, which mdi has
                 never had (#374), so the button shipped with an empty gap
                 where its icon should be. mdi:google is a real name. -->
            <Icon name="mdi:google" class="mr-2 h-4 w-4" />
            Google Import
          </a>
        </Button>
        <Button as-child variant="outline">
          <NuxtLink href="/batches">
            <Icon name="mdi:view-list" class="mr-2 h-4 w-4" />
            List View
          </NuxtLink>
        </Button>
        <Button as-child>
          <NuxtLink href="/batches/newBatch">
            <Icon name="mdi:plus" class="mr-2 h-4 w-4" />
            New Batch
          </NuxtLink>
        </Button>
      </div>
    </header>

    <!-- Loading State -->
    <div v-if="loading" class="text-center py-12">
      <p class="text-muted-foreground">Loading batches...</p>
    </div>

    <!-- Error State -->
    <div v-else-if="error" class="text-center py-12">
      <p class="text-destructive">{{ error }}</p>
    </div>

    <!-- Empty State -->
    <Card v-else-if="batches.length === 0" class="text-center py-12">
      <CardHeader>
        <Icon name="mdi:beer" class="mx-auto h-12 w-12 text-muted-foreground" />
        <CardTitle>No batches yet</CardTitle>
        <p class="text-muted-foreground">
          Start your first brew by creating a batch from a recipe
        </p>
      </CardHeader>
      <CardContent>
        <Button as-child>
          <NuxtLink href="/batches/newBatch">
            <Icon name="mdi:plus" class="mr-2 h-4 w-4" />
            Create First Batch
          </NuxtLink>
        </Button>
      </CardContent>
    </Card>

    <!-- Timeline View -->
    <div v-else class="space-y-6">
      <!-- Stats Cards -->
      <div class="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader class="pb-3">
            <div class="flex items-center justify-between">
              <p class="text-sm font-medium text-muted-foreground">Total Batches</p>
              <Icon name="mdi:beer-outline" class="h-4 w-4 text-muted-foreground" />
            </div>
          </CardHeader>
          <CardContent>
            <div class="text-2xl font-bold">{{ batches.length }}</div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader class="pb-3">
            <div class="flex items-center justify-between">
              <p class="text-sm font-medium text-muted-foreground">Active Batches</p>
              <Icon name="mdi:chart-bubble" class="h-4 w-4 text-muted-foreground" />
            </div>
          </CardHeader>
          <CardContent>
            <div class="text-2xl font-bold">{{ activeBatches.length }}</div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader class="pb-3">
            <div class="flex items-center justify-between">
              <p class="text-sm font-medium text-muted-foreground">Completed</p>
              <Icon name="mdi:check-circle" class="h-4 w-4 text-muted-foreground" />
            </div>
          </CardHeader>
          <CardContent>
            <div class="text-2xl font-bold">{{ completedBatches.length }}</div>
          </CardContent>
        </Card>
      </div>

      <!-- Tabbed Timeline View -->
      <Tabs default-value="all" class="space-y-4">
        <TabsList>
          <TabsTrigger value="all">
            All Batches ({{ batches.length }})
          </TabsTrigger>
          <TabsTrigger value="active">
            Active ({{ activeBatches.length }})
          </TabsTrigger>
          <TabsTrigger value="completed">
            Completed ({{ completedBatches.length }})
          </TabsTrigger>
        </TabsList>

        <TabsContent value="all" class="space-y-4">
          <BatchGanttTimeline :batches="batches" :highlighted-batch-id="highlightedBatchId" />
        </TabsContent>

        <TabsContent value="active" class="space-y-4">
          <BatchGanttTimeline :batches="activeBatches" />
        </TabsContent>

        <TabsContent value="completed" class="space-y-4">
          <BatchGanttTimeline :batches="completedBatches" />
        </TabsContent>
      </Tabs>
    </div>
  </div>
</template>
