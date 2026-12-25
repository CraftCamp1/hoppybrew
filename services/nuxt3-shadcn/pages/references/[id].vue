<template>
  <div>
    <!-- Header -->
    <header>
      <div>
        <h1 class="text-2xl font-semibold">Edit Reference</h1>
      </div>
    </header>

    <!-- Main section -->
    <main>
      <div v-if="isLoading">
        <Loading :title="isLoadingTitle" />
      </div>
      <div
        v-if="loadError"
        class="bg-destructive/10 text-destructive border border-destructive rounded-lg p-4 mb-4"
        role="alert"
      >
        {{ loadError }}
      </div>
      <!-- No form when the load failed: an empty one reads as a new record. -->
      <div v-if="!isLoading && !loadError">
        <form @submit.prevent="updateReference">
          <!-- Form fields -->
          <div class="grid grid-cols-1 gap-4">
            <div class="border-2 p-4">
              <div>
                <label for="name">Name:</label>
                <input
                  id="name"
                  v-model="reference.name"
                  type="text"
                  required
                  placeholder="Name"
                  class="border-2 border-input rounded-lg p-2 w-full"
                />
              </div>
              <div>
                <label for="url">URL:</label>
                <input
                  id="url"
                  v-model="reference.url"
                  type="url"
                  required
                  placeholder="https://example.com"
                  class="border-2 border-input rounded-lg p-2 w-full"
                />
              </div>
              <div>
                <label for="description">Description:</label>
                <textarea
                  id="description"
                  v-model="reference.description"
                  placeholder="Description"
                  class="border-2 border-input rounded-lg p-2 w-full"
                ></textarea>
              </div>
              <div>
                <label for="category">Category:</label>
                <input
                  id="category"
                  v-model="reference.category"
                  type="text"
                  placeholder="Category"
                  class="border-2 border-input rounded-lg p-2 w-full"
                />
              </div>
            </div>
          </div>
        </form>
      </div>
    </main>

    <!-- Footer -->
    <footer class="flex justify-end gap-4 mt-8">
      <!-- Nothing to save if the record never loaded (id would still be 0). -->
      <Button :disabled="isLoading || !!loadError" @click="updateReference">
        {{ isLoading ? 'Saving...' : 'Save' }}
      </Button>
      <Button :disabled="isLoading" @click="cancel">Cancel</Button>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useApi } from '@/composables/useApi'
import { useToast } from '@/composables/useToast'
import { pickWriteFields } from '@/composables/writePayload'
import { tx } from '@/lib/translate'

const router = useRouter()
const route = useRoute()
// useApi goes through fetch, which plugins/auth.client.ts wraps to attach the
// bearer token. This page used axios (XHR) and so saved nothing while signed
// in -- 401, no message (GitHub #365).
const api = useApi()

const reference = ref({
  id: 0,
  name: '',
  url: '',
  description: '',
  category: '',
})

const isLoading = ref(false)
const isLoadingTitle = ref(tx('Loading...'))
const loadError = ref('')
const toast = useToast()

async function getReferenceProfile(id: number) {
  isLoading.value = true
  isLoadingTitle.value = tx('Loading reference...')
  loadError.value = ''
  // useApi.get reports through `error` rather than a toast, so say it here --
  // otherwise a failed load leaves an empty form that looks like a new record.
  const { data, error } = await api.get<typeof reference.value>(
    `/references/${id}`
  )
  isLoading.value = false
  if (error.value || !data.value) {
    loadError.value = tx('Could not load this reference: {0}', [error.value || tx('no data returned')])
    toast.error(loadError.value)
    return
  }
  reference.value = data.value
}

async function updateReference() {
  isLoading.value = true
  isLoadingTitle.value = tx('Updating reference...')
  // useApi raises an error toast on a failed mutation, so a rejected save is
  // visible instead of ending up in the console only.
  // The fetched reference, less its id and timestamps (a 422 since #430).
  const { error } = await api.put(
    `/references/${reference.value.id}`,
    pickWriteFields(reference.value, 'ReferenceUpdate')
  )
  isLoading.value = false
  if (!error.value) router.back()
}

function cancel() {
  router.back()
}

onMounted(() => {
  const id = route.params.id
  getReferenceProfile(Number(id))
})
</script>
