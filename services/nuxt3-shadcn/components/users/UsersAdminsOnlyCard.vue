<template>
  <!-- Not an admin. The API refuses the list anyway (403); this says so in a
       sentence instead of letting the page show an empty table and an
       error. No request is sent from here at all. -->
  <Card>
    <CardHeader>
      <CardTitle>Admins only</CardTitle>
      <CardDescription>
        Accounts are managed by an administrator.
      </CardDescription>
    </CardHeader>
    <CardContent class="space-y-4 text-sm text-muted-foreground">
      <p>
        You are signed in as
        <span class="font-medium text-foreground">{{ user?.username }}</span>
        ({{ roleLabel(user?.role) }}). Ask an administrator if you need an
        account created or changed.
      </p>
      <p>
        You can change your own name, email address and password on your own
        account page.
      </p>
      <Button variant="outline" class="h-11 sm:h-10" @click="goToAccount">
        Go to My account
      </Button>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/** What a non-admin reads on /users instead of the account list. */
import { roleLabel, type CurrentUser } from '@/composables/useCurrentUser'

defineProps<{
  /** Who this browser is signed in as. */
  user: CurrentUser | null
}>()

const emit = defineEmits<{
  /** "Go to My account" was pressed. */
  account: []
}>()

const goToAccount = () => emit('account')
</script>
