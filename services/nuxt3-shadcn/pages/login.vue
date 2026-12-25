<script setup lang="ts">
import { ref } from 'vue'
import { safeReturnPath } from '~/composables/returnPath'
import { tx } from '@/lib/translate'

definePageMeta({ layout: false })

const { login } = useAuth()
const route = useRoute()

const username = ref('')
const password = ref('')
const error = ref<string | null>(null)
const loading = ref(false)

async function submit() {
  error.value = null
  loading.value = true
  try {
    await login(username.value, password.value)
    const redirect = safeReturnPath(route.query.redirect)
    await navigateTo(redirect)
  } catch (e) {
    error.value = e instanceof Error ? e.message : tx('Login failed')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="min-h-screen flex items-center justify-center bg-muted/30 p-4">
    <form
      class="w-full max-w-sm space-y-4 rounded-xl border border-border bg-background p-6 shadow-sm"
      @submit.prevent="submit"
    >
      <div class="flex flex-col items-center text-center space-y-2">
        <Logo :show-name="false" class="justify-center" />
        <div class="space-y-1">
          <h1><LogoName class="h-8 mx-auto" /></h1>
          <p class="text-sm text-muted-foreground">Sign in to continue</p>
        </div>
      </div>

      <div class="space-y-1">
        <label for="username" class="text-sm font-medium">Username</label>
        <input
          id="username"
          v-model="username"
          type="text"
          autocomplete="username"
          required
          class="w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </div>

      <div class="space-y-1">
        <label for="password" class="text-sm font-medium">Password</label>
        <input
          id="password"
          v-model="password"
          type="password"
          autocomplete="current-password"
          required
          class="w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </div>

      <p v-if="error" class="text-sm text-destructive">{{ error }}</p>

      <button
        type="submit"
        :disabled="loading"
        class="w-full rounded-md bg-primary px-3 py-2 pointer-coarse:min-h-10 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-60"
      >
        {{ loading ? 'Signing in…' : 'Sign in' }}
      </button>
    </form>
  </div>
</template>
