<template>
  <div class="space-y-6">
    <!-- Main Content. Decided by the batch alone, not by the shared
         `loading`: every save and refetch used to set that, and the page
         swapped everything -- the planning card's half-typed boxes, an open
         dialog mid-close (#636) -- for the spinner. -->
    <div v-if="currentBatch" class="space-y-6">
      <!-- Common Header with Phase Navigation -->
      <BatchHeader
        :batch="currentBatch"
        :current-phase="currentBatch.status"
        @phase-change="handleViewPhase"
        @open-schedule="openSchedule"
        @open-notes="addNote"
        @open-stock="openStock"
        @edit="showEditDialog = true"
        @duplicate="duplicateBatch"
        @delete="confirmDeleteBatch"
        @owner-changed="fetchBatch"
      />

      <!-- Batch Phase Navigation (Timeline) -->
      <Card>
        <CardContent class="p-6">
          <BatchPhaseNavigation
            :current-phase="currentBatch.status"
            :viewing-phase="viewingPhase"
            :batch-data="currentBatch"
            :history="history"
            @phase-change="handleViewPhase"
          />
        </CardContent>
      </Card>

      <!-- The measured results are no longer above every phase (owner, 9 Dec
           2026): the fermentation page carries the as-brewed figures in its
           status strip and the wort card folded under the chart; the complete
           phase has them all, as the results at the end. -->

      <!-- Phase Content -->
      <!-- Each phase is wrapped in its own <KeepAlive> so switching the *viewed*
           phase doesn't unmount/remount the component — which previously re-ran
           every onMounted fetch (recipes, equipment, water/mash/fermentation
           profiles, stock) on each switch, making the data slow to reappear.
           KeepAlive needs exactly one child, hence one wrapper per phase. -->
      <!-- `grid-cols-1` is load-bearing (#449). Without a column definition the
           grid's one implicit track is sized by its widest child's min-content,
           and a phase holds text that must not wrap (a truncated task title, a
           wide table). The track then grew to that width -- 476px, later 1600px,
           on a 390px phone -- every card stretched to fill it, and the page
           wrapper's overflow-x-clip cut the right-hand side off with no way to
           scroll to it. `grid-cols-1` is minmax(0, 1fr): the track is the
           width of the page and the content truncates or scrolls inside it. -->
      <div class="grid grid-cols-1 gap-6">
        <!-- Planning Phase -->
        <KeepAlive>
          <BatchPlanningPhase
            v-if="viewingPhase === 'planning'"
            :batch="currentBatch"
            :stock-revision="stockRevision"
            @start-brew="startBrewDay"
            @update-batch="handleBatchUpdate"
            @refetch="fetchBatch"
            @view-phase="handleViewPhase"
          >
            <template #brew-schedule>
              <BatchBrewScheduleCard
                :id="BREW_SCHEDULE_ID"
                v-model:new-task-title="newTaskTitle"
                v-model:new-subtask-title="newSubtaskTitle"
                v-model:adding-subtask-for="addingSubtaskFor"
                class="scroll-mt-[calc(var(--batch-sticky-bars,6.125rem)_+_1rem)]"
                :tasks="tasks"
                :tasks-loading="tasksLoading"
                :seeding="seeding"
                :adding-task="addingTask"
                :task-saving-id="taskSavingId"
                :read-only="readOnly"
                @seed="seedDefaults"
                @toggle="toggleTaskComplete"
                @edit="openTaskEdit"
                @remove="removeTask"
                @add-task="addTask"
                @add-subtask="addSubtask"
              />
              <BatchTaskEditDialog
                v-model:open="showTaskEditDialog"
                :task="editingTask"
                :tasks="tasks"
                @save="saveTaskFromDialog"
              />
            </template>
          </BatchPlanningPhase>
        </KeepAlive>

        <!-- Brew Day Phase -->
        <KeepAlive>
          <BatchBrewingPhase
            v-if="viewingPhase === 'brewing'"
            :batch="currentBatch"
            :notes-revision="notesRevision"
            @start-fermentation="startFermentation"
            @update-batch="handleBatchUpdate"
            @refetch="fetchBatch"
            @steps-changed="loadTasks"
          />
        </KeepAlive>

        <!-- Fermentation Phase -->
        <KeepAlive>
          <BatchFermentationPhase
            v-if="viewingPhase === 'fermenting'"
            :batch="currentBatch"
            :notes-revision="notesRevision"
            @start-conditioning="startConditioning"
            @packaged="handlePackaged"
            @update-batch="handleBatchUpdate"
            @refetch="fetchBatch"
            @steps-changed="loadTasks"
          />
        </KeepAlive>

        <!-- Where the wort went: the transfer into the fermenter is what this
             phase starts with, so it is here -- under the chart and folded,
             because the trend is what this page is for. Outside the
             KeepAlive, which takes exactly one child. A drink not made from
             wort (a cider) has no kettle volumes and no efficiency, so it has
             no such card: its volume into the fermenter is on the Must step. -->
        <BatchBrewVolumes
          v-if="viewingPhase === 'fermenting' && isWortBased(currentBatch.beverage_type)"
          :batch="currentBatch"
          collapsible
        />

        <!-- Conditioning Phase: kegged or bottled. Packaging is the step into
             it, not a phase of its own (2.3.0); a batch still in the legacy
             `packaging` status is viewed here too (`phaseOfStatus`). -->
        <KeepAlive>
          <BatchConditioningPhase
            v-if="viewingPhase === 'conditioning'"
            :batch="currentBatch"
            @packaged="handlePackaged"
            @conditioning-saved="handleConditioningSaved"
            @taste-saved="handleTasteSaved"
            @complete-batch="completeBatch"
            @update-batch="handleBatchUpdate"
            @refetch="fetchBatch"
            @steps-changed="loadTasks"
          />
        </KeepAlive>

        <!-- Completed / Archived -->
        <KeepAlive>
          <BatchCompletedPhase
            v-if="['complete', 'archived'].includes(viewingPhase as string)"
            :batch="currentBatch"
            :history="history"
            :archiving="archiving"
            @archive-batch="archiveBatch"
            @taste-saved="handleTasteSaved"
            @update-batch="handleBatchUpdate"
          />
        </KeepAlive>
      </div>

      <!-- Edit Batch Dialog -->
      <BatchEditDialog
        v-model:open="showEditDialog"
        :batch="currentBatch"
        :busy="editSaving"
        @save="saveEditDialog"
      />

      <!-- What the batch takes out of stock: on Start Brew Day, and from the
           header menu for a batch that was brewed without it. -->
      <BatchStockDialog
        v-model:open="stockOpen"
        v-model:rows="stockRows"
        :mode="stockMode"
        :start-label="beverageTypeDefinition(currentBatch.beverage_type).brewDay.startLabel"
        :loading="stockLoading"
        :failed="stockFailed"
        :busy="stockBusy"
        :stock="stockItems"
        :done="stockDone"
        :short="stockShort"
        @confirm="confirmStock"
        @retry="loadStock"
        @put-back="putStockBack"
      />

      <!-- The header menu's "Notes": a note on the batch's timeline (#550),
           the same notes the Brew Log, the fermentation tracker and its chart
           show. Its old BatchNoteDialog emitted a message the page threw away
           (it only refetched the batch), and is gone. -->
      <BatchAnnotationDialog
        v-model:open="noteDialog.open"
        :busy="noteDialog.busy"
        :error="noteDialog.error"
        note-description="A note on this batch's timeline, shown in the Brew Log and on the fermentation chart."
        @save="saveNote"
      />

    </div>

    <!-- Error State: the batch itself could not be loaded. A refused save is
         not this; it is a toast over the batch (#628). -->
    <div v-else-if="error" class="text-center py-12" data-testid="batch-load-error">
      <Card>
        <CardHeader>
          <Icon
            name="mdi:alert-circle"
            class="mx-auto h-12 w-12 text-destructive"
          />
          <CardTitle class="text-destructive">Error Loading Batch</CardTitle>
          <CardDescription>{{ error }}</CardDescription>
        </CardHeader>
        <CardFooter class="justify-center">
          <Button variant="outline" @click="fetchBatch">
            <Icon name="mdi:refresh" class="mr-2 h-4 w-4" />
            Try Again
          </Button>
        </CardFooter>
      </Card>
    </div>

    <!-- Loading State: only until the batch is first here. -->
    <div v-else class="flex items-center justify-center h-96" data-testid="batch-loading">
      <div class="text-center space-y-4">
        <div
          class="animate-spin rounded-full h-12 w-12 border-b-2 border-primary mx-auto"
        ></div>
        <p class="text-muted-foreground">Loading batch details...</p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * Batch page: one batch, with its phases and the Brew Schedule.
 *
 * Split into a component (components/batch/schedule/BatchBrewScheduleCard.vue)
 * and composables (#66): `useBatchDetail` holds the batch, the viewed phase,
 * the history, the transitions, the note dialog and the actions, with
 * `useBatchTasks` for the task list; the pure helpers are in
 * `batchSchedule.ts`.
 */
import { computed, defineAsyncComponent } from 'vue'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  CardFooter,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Icon } from '#components'

// On every phase: loaded with the page.
import BatchHeader from '@/components/batch/BatchHeader.vue'
import BatchPhaseNavigation from '@/components/batch/BatchPhaseNavigation.vue'
import { batchPhaseLoaders, preloadBatchPhases } from '@/components/batch/phaseChunks'
import { BREW_SCHEDULE_ID, useBatchDetail } from '@/composables/useBatchDetail'
import { useAiPage } from '@/composables/useAiChat'
import { provideBeverageType } from '@/composables/useBeverageNoun'
import { beverageTypeDefinition, isWortBased } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

// Each phase, the Brew Schedule and the dialogs in chunks of their own
// (#647); see `components/batch/phaseChunks.ts`.
const BatchPlanningPhase = defineAsyncComponent(batchPhaseLoaders.planning)
const BatchBrewingPhase = defineAsyncComponent(batchPhaseLoaders.brewing)
const BatchFermentationPhase = defineAsyncComponent(batchPhaseLoaders.fermenting)
const BatchConditioningPhase = defineAsyncComponent(batchPhaseLoaders.conditioning)
const BatchCompletedPhase = defineAsyncComponent(batchPhaseLoaders.complete)
const BatchBrewVolumes = defineAsyncComponent(() => import('@/components/batch/BatchBrewVolumes.vue'))
const BatchBrewScheduleCard = defineAsyncComponent(() => import('@/components/batch/schedule/BatchBrewScheduleCard.vue'))
const BatchEditDialog = defineAsyncComponent(() => import('@/components/batch/BatchEditDialog.vue'))
const BatchAnnotationDialog = defineAsyncComponent(() => import('@/components/batch/BatchAnnotationDialog.vue'))
const BatchStockDialog = defineAsyncComponent(() => import('@/components/batch/BatchStockDialog.vue'))
const BatchTaskEditDialog = defineAsyncComponent(() => import('@/components/batch/BatchTaskEditDialog.vue'))
preloadBatchPhases()

const {
  currentBatch,
  readOnly,
  error,
  viewingPhase,
  history,
  archiving,
  showEditDialog,
  fetchBatch,
  handleViewPhase,
  startBrewDay,
  stock: batchStock,
  confirmStock,
  startFermentation,
  startConditioning,
  handlePackaged,
  handleConditioningSaved,
  completeBatch,
  archiveBatch,
  handleTasteSaved,
  handleBatchUpdate,
  editSaving,
  saveEditDialog,
  noteDialog,
  notesRevision,
  addNote,
  saveNote,
  openSchedule,
  confirmDeleteBatch,
  duplicateBatch,
  tasks,
  tasksLoading,
  taskSavingId,
  newTaskTitle,
  addingTask,
  seeding,
  editingTask,
  showTaskEditDialog,
  loadTasks,
  toggleTaskComplete,
  removeTask,
  openTaskEdit,
  saveTaskFromDialog,
  addTask,
  seedDefaults,
  addingSubtaskFor,
  newSubtaskTitle,
  addSubtask,
} = useBatchDetail()
const {
  open: stockOpen,
  mode: stockMode,
  rows: stockRows,
  stock: stockItems,
  loading: stockLoading,
  failed: stockFailed,
  busy: stockBusy,
  done: stockDone,
  short: stockShort,
  revision: stockRevision,
  load: loadStock,
  openFromMenu: openStock,
  putBack: putStockBack,
} = batchStock

// What this batch makes, for every sentence under this page that names it
// ("this beer", "the cider"): composables/useBeverageNoun.ts.
provideBeverageType(() => currentBatch.value?.beverage_type)

// What the AI chat, when there is one, sees of this page.
useAiPage(() =>
  currentBatch.value
    ? {
        kind: 'batch',
        id: Number(currentBatch.value.id),
        name: currentBatch.value.batch_name,
        beverageType: currentBatch.value.beverage_type,
        reload: fetchBatch,
      }
    : null
)

// Set page title
useHead({
  title: computed(() =>
    currentBatch.value
      ? tx('{0} - HoppyBrew', [currentBatch.value.batch_name])
      : tx('Batch Details - HoppyBrew')
  ),
})
</script>

<style scoped>
@media print {
  .sticky {
    position: static !important;
  }

  nav,
  button,
  .no-print {
    display: none !important;
  }
}
</style>
