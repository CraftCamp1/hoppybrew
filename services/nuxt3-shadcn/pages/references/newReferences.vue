<template>
  <div>
    <!-- Header -->
    <header>
      <div>
        <h1 class="text-2xl font-semibold">Create a New Reference</h1>
      </div>
    </header>

    <!-- Main section -->
    <main>
      <div v-if="isLoading">
        <Loading :title="isLoadingTitle" />
      </div>
      <div v-if="!isLoading">
        <form @submit.prevent="createReference">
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
          <!-- Footer -->
          <!-- The whole form is replaced by <Loading> while a save is in
               flight, so these buttons need no disabled state of their own. -->
          <footer class="flex justify-end gap-4 mt-8">
            <Button @click="createReference">Save</Button>
            <Button @click="cancel">Cancel</Button>
          </footer>
        </form>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useApi } from '@/composables/useApi'
import { tx } from '@/lib/translate'

const router = useRouter()
// useApi goes through fetch, which plugins/auth.client.ts wraps to attach the
// bearer token. This page used axios (XHR) and so saved nothing while signed
// in -- 401, no message (GitHub #365).
const api = useApi()

const reference = ref({
  name: '',
  url: '',
  description: '',
  category: '',
})

const isLoading = ref(false)
const isLoadingTitle = ref(tx('Loading...'))

async function createReference() {
  isLoading.value = true
  isLoadingTitle.value = tx('Saving reference...')
  // useApi raises an error toast on a failed mutation, so a rejected save is
  // visible instead of ending up in the console only.
  const { error } = await api.post('/references', reference.value)
  isLoading.value = false
  if (!error.value) router.push('/references')
}

function cancel() {
  router.push('/references')
}
</script>
