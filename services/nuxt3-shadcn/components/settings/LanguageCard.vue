<template>
  <Card>
    <CardHeader>
      <CardTitle>Language</CardTitle>
      <CardDescription>The language of the menus and texts, in this browser</CardDescription>
    </CardHeader>
    <CardContent class="space-y-2">
      <Label for="app-language">Language</Label>
      <Select :model-value="chosen" @update:model-value="choose">
        <SelectTrigger id="app-language" class="md:max-w-sm" data-testid="app-language">
          <SelectValue placeholder="Select language" />
        </SelectTrigger>
        <SelectContent translate="no">
          <SelectItem v-for="language in LANGUAGES" :key="language.code" :value="language.code" :lang="language.code">
            {{ language.name }}
          </SelectItem>
        </SelectContent>
      </Select>
      <p class="text-xs text-muted-foreground">
        Texts that are not translated yet are shown in English. Your recipes and
        notes stay as you wrote them.
      </p>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/**
 * Settings > Language. The page is loaded again after a change: every text on
 * it was looked up when it was drawn.
 */
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { isLanguage, LANGUAGE_KEY, LANGUAGES, storedLanguage } from '@/lib/translate'

const chosen = storedLanguage()

const choose = (code: unknown) => {
  if (!isLanguage(code) || code === chosen) return
  try {
    localStorage.setItem(LANGUAGE_KEY, code)
  } catch {
    // No storage in this browser: nothing can be remembered.
    return
  }
  window.location.reload()
}
</script>
