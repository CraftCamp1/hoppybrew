<template>
  <Card>
    <CardHeader>
      <CardTitle>Account</CardTitle>
      <CardDescription>
        Your own name, email address and password
      </CardDescription>
    </CardHeader>
    <CardContent class="flex flex-col gap-3 sm:flex-row">
      <Button variant="outline" class="h-11 sm:h-10" @click="goToAccount">
        My account
      </Button>
      <Button
        v-if="isAdmin"
        variant="outline"
        class="h-11 sm:h-10"
        @click="goToUsers"
      >
        Manage users
      </Button>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/**
 * Settings > Account (#436). A card of its own rather than part of Users,
 * because the two have different audiences: everyone has an account of their
 * own, and only an administrator sees the other people's.
 */
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'

defineProps<{
  /** Whether to offer the Users link. */
  isAdmin: boolean
}>()

const goToAccount = () => navigateTo('/account')
const goToUsers = () => navigateTo('/users')
</script>
