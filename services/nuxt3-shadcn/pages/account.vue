<template>
  <div class="w-full py-6 space-y-6 max-w-2xl">
    <header>
      <h1 class="text-2xl font-semibold sm:text-3xl">My account</h1>
      <p class="text-muted-foreground mt-1">
        Your name, your email address and your password.
      </p>
    </header>

    <div v-if="!identityKnown" class="flex justify-center py-12">
      <Icon name="lucide:loader-circle" class="h-8 w-8 animate-spin text-primary" />
    </div>

    <Alert v-else-if="!user" variant="destructive">
      <Icon name="lucide:circle-alert" class="h-4 w-4" />
      <AlertTitle>Not signed in</AlertTitle>
      <AlertDescription>
        HoppyBrew could not read your account. Sign in again.
      </AlertDescription>
    </Alert>

    <template v-else>
      <Card>
        <CardHeader>
          <CardTitle>Who you are</CardTitle>
          <CardDescription>
            The username and the role are set by an administrator.
          </CardDescription>
        </CardHeader>
        <CardContent class="space-y-6">
          <dl class="grid grid-cols-1 gap-4 sm:grid-cols-2 text-sm">
            <div>
              <dt class="text-muted-foreground">Username</dt>
              <dd class="font-medium">{{ user.username }}</dd>
            </div>
            <div>
              <dt class="text-muted-foreground">Role</dt>
              <dd class="font-medium">{{ roleLabel(user.role) }}</dd>
            </div>
          </dl>

          <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div class="space-y-2">
              <Label for="account-first-name">First name</Label>
              <Input
                id="account-first-name"
                v-model="profileForm.first_name"
                class="h-11"
              />
            </div>
            <div class="space-y-2">
              <Label for="account-last-name">Last name</Label>
              <Input
                id="account-last-name"
                v-model="profileForm.last_name"
                class="h-11"
              />
            </div>
          </div>

          <div class="space-y-2">
            <Label for="account-email">Email</Label>
            <Input
              id="account-email"
              v-model="profileForm.email"
              type="email"
              class="h-11"
            />
          </div>

          <Alert v-if="profileError" variant="destructive">
            <Icon name="lucide:circle-alert" class="h-4 w-4" />
            <AlertTitle>Not saved</AlertTitle>
            <AlertDescription>{{ profileError }}</AlertDescription>
          </Alert>
          <p v-else-if="profileSaved" class="text-sm text-good">
            Saved.
          </p>

          <Button
            class="h-11 sm:h-10 w-full sm:w-auto"
            :disabled="savingProfile"
            @click="saveProfile"
          >
            {{ savingProfile ? 'Saving...' : 'Save' }}
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Change your password</CardTitle>
          <CardDescription>
            Enter the password you signed in with, then the new one twice.
          </CardDescription>
        </CardHeader>
        <CardContent class="space-y-4">
          <div class="space-y-2">
            <Label for="account-current-password">Current password</Label>
            <Input
              id="account-current-password"
              v-model="passwordForm.current_password"
              type="password"
              class="h-11"
              autocomplete="current-password"
            />
          </div>
          <div class="space-y-2">
            <Label for="account-new-password">New password</Label>
            <Input
              id="account-new-password"
              v-model="passwordForm.password"
              type="password"
              class="h-11"
              autocomplete="new-password"
            />
            <p class="text-xs text-muted-foreground">
              At least {{ MIN_PASSWORD_LENGTH }} characters.
            </p>
          </div>
          <div class="space-y-2">
            <Label for="account-confirm-password">New password again</Label>
            <Input
              id="account-confirm-password"
              v-model="passwordForm.confirm"
              type="password"
              class="h-11"
              autocomplete="new-password"
            />
          </div>

          <Alert v-if="passwordError" variant="destructive">
            <Icon name="lucide:circle-alert" class="h-4 w-4" />
            <AlertTitle>Password not changed</AlertTitle>
            <AlertDescription>{{ passwordError }}</AlertDescription>
          </Alert>
          <p v-else-if="passwordChanged" class="text-sm text-good">
            Your password has been changed. Use the new one next time you sign
            in.
          </p>

          <Button
            class="h-11 sm:h-10 w-full sm:w-auto"
            :disabled="savingPassword"
            @click="submitPassword"
          >
            {{ savingPassword ? 'Changing...' : 'Change password' }}
          </Button>
        </CardContent>
      </Card>

      <Card v-if="isAdmin">
        <CardHeader>
          <CardTitle>Other accounts</CardTitle>
          <CardDescription>
            You are an administrator, so you can manage everyone's accounts.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button variant="outline" class="h-11 sm:h-10" @click="goToUsers">
            Manage users
          </Button>
        </CardContent>
      </Card>
    </template>
  </div>
</template>

<script setup lang="ts">
/**
 * My account - the page everyone has, whatever their role (#436).
 *
 * The split from `/users` follows the permission table: name, email and your
 * own password are yours to change, while the username, the role and the
 * active flag are an administrator's (GitHub #436). So this page does not show
 * a role selector at all rather than showing one that answers 403.
 *
 * The password form sends the current password because the API requires it for
 * a self change: a token lifted out of a browser must not be enough to lock
 * the owner out of their own account.
 */
import { ref, computed, onMounted, watch } from 'vue'
import { roleLabel } from '@/composables/useCurrentUser'
import {
  MIN_PASSWORD_LENGTH,
  passwordChangeProblem,
  type UserEdit,
} from '@/composables/useUsers'
import { tx } from '@/lib/translate'

const {
  user,
  isAdmin,
  loaded: identityKnown,
  load: loadIdentity,
  refresh: refreshIdentity,
} = useCurrentUser()
const { updateUser, changeOwnPassword } = useUsers()

const profileForm = ref({ first_name: '', last_name: '', email: '' })
const profileError = ref<string | null>(null)
const profileSaved = ref(false)
const savingProfile = ref(false)

const passwordForm = ref({ current_password: '', password: '', confirm: '' })
const passwordError = ref<string | null>(null)
const passwordChanged = ref(false)
const savingPassword = ref(false)

const fillProfileForm = () => {
  profileForm.value = {
    first_name: user.value?.first_name || '',
    last_name: user.value?.last_name || '',
    email: user.value?.email || '',
  }
}

onMounted(async () => {
  await loadIdentity()
  fillProfileForm()
})
// The identity may already be cached from the sidebar, in which case `load()`
// resolves without ever touching `user` - so follow the state rather than only
// the call.
watch(user, fillProfileForm)

const goToUsers = () => navigateTo('/users')

/** Only what changed, so an unchanged email is not sent back as a duplicate. */
const profileChanges = computed<UserEdit>(() => {
  const changes: UserEdit = {}
  if (!user.value) return changes
  if (profileForm.value.email.trim() !== user.value.email) {
    changes.email = profileForm.value.email.trim()
  }
  if (profileForm.value.first_name !== (user.value.first_name || '')) {
    changes.first_name = profileForm.value.first_name || null
  }
  if (profileForm.value.last_name !== (user.value.last_name || '')) {
    changes.last_name = profileForm.value.last_name || null
  }
  return changes
})

const saveProfile = async () => {
  if (!user.value) return
  profileError.value = null
  profileSaved.value = false
  const changes = profileChanges.value
  if (!Object.keys(changes).length) {
    profileSaved.value = true
    return
  }
  if (changes.email !== undefined && !changes.email.includes('@')) {
    profileError.value = tx('Enter a valid email address.')
    return
  }
  savingProfile.value = true
  const { error: failure } = await updateUser(user.value.id, changes)
  savingProfile.value = false
  if (failure.value) {
    profileError.value = failure.value
    return
  }
  profileSaved.value = true
  await refreshIdentity()
}

const submitPassword = async () => {
  if (!user.value) return
  passwordError.value = null
  passwordChanged.value = false
  const problem = passwordChangeProblem(passwordForm.value)
  if (problem) {
    passwordError.value = problem
    return
  }
  savingPassword.value = true
  const { error: failure } = await changeOwnPassword(
    user.value.id,
    passwordForm.value.current_password,
    passwordForm.value.password
  )
  savingPassword.value = false
  if (failure.value) {
    passwordError.value = failure.value
    return
  }
  passwordChanged.value = true
  passwordForm.value = { current_password: '', password: '', confirm: '' }
}
</script>
