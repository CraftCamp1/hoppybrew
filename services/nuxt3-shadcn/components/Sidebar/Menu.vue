<template>
  <div class="flex flex-col h-full">
    <!-- Header with Logo (shared <Logo> — identical to the mobile header).
         Folded to a rail it keeps only the mark, with the unfold button
         under it. -->
    <header
      class="border-b border-border"
      :class="rail ? 'flex flex-col items-center gap-2 px-2 py-3' : 'flex items-center justify-between gap-2 p-4'"
    >
      <Logo :show-name="!rail">
        <template #subtitle>
          <p class="text-xs text-muted-foreground" :title="versionTitle">
            v{{ appVersion }}<span v-if="gitShaShort"> · {{ gitShaShort }}</span>
          </p>
        </template>
      </Logo>
      <button
        v-if="collapsible"
        type="button"
        class="p-1.5 rounded-md text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground"
        :aria-label="rail ? 'Expand menu' : 'Collapse menu'"
        :title="rail ? 'Expand menu' : 'Collapse menu'"
        :aria-expanded="!rail"
        data-testid="sidebar-toggle"
        @click="toggleRail()"
      >
        <Icon :name="rail ? 'lucide:panel-left-open' : 'lucide:panel-left-close'" class="w-5 h-5" />
      </button>
    </header>

    <!-- Navigation -->
    <ScrollArea class="flex-1 py-4" :class="rail ? 'px-2' : 'px-3'">
      <nav :class="rail ? 'space-y-0.5' : 'space-y-1'">
        <!-- Dashboard - always visible -->
        <SidebarNavItem title="Dashboard" path="/dashboard" icon="lucide:layout-dashboard" />
        <SidebarNavItem title="Calendar" path="/calendar" icon="lucide:calendar-days" />
        <!-- Only while the AI chat is on. Not in the phone's menu: the bar
             above it has the button. -->
        <AiChatButton v-if="collapsible" />

        <!-- Brewing Section -->
        <SidebarNavGroup title="Brewing" icon="lucide:beer" :default-open="true">
          <SidebarNavItem title="Recipes" path="/recipes" icon="lucide:book-open" />
          <SidebarNavItem title="Batches" path="/batches" icon="lucide:flask-conical" />
          <SidebarNavItem title="Styles" path="/beer-styles" icon="lucide:palette" />
        </SidebarNavGroup>

        <!-- Inventory Section -->
        <SidebarNavGroup title="Inventory" icon="lucide:warehouse" :default-open="true">
          <SidebarNavItem title="Manage Inventory" path="/inventory/manage" icon="lucide:package" />
          <SidebarNavItem title="Shopping List" path="/inventory/shopping-list" icon="lucide:shopping-cart" />
          <SidebarNavItem title="Orders" path="/inventory/orders" icon="lucide:clipboard-list" />
        </SidebarNavGroup>

        <!-- Library Section: what other people made, and what there is to
             learn. Shared Recipes is the public collection, not your own
             recipes (Brewing, Recipes). -->
        <SidebarNavGroup title="Library" icon="lucide:library" :default-open="false">
          <SidebarNavItem title="Shared Recipes" path="/library/recipes" icon="lucide:users" />
          <SidebarNavItem title="Flavour Wheel" path="/library/flavours" icon="lucide:chart-pie" />
          <SidebarNavItem title="Tasting Journal" path="/library/journal" icon="lucide:notebook-pen" />
          <SidebarNavItem title="Videos" path="/library/videos" icon="lucide:play-circle" />
        </SidebarNavGroup>

        <!-- Shopping Section -->
        <SidebarNavGroup title="Shopping" icon="lucide:shopping-bag" :default-open="false">
          <SidebarNavItem title="Products" path="/products" icon="lucide:tags" />
          <SidebarNavItem title="Suppliers" path="/suppliers" icon="lucide:truck" />
        </SidebarNavGroup>

        <!-- Profiles Section. No "Overview": the hub it opened only repeated
             these four links (#122), and /profiles now redirects to Equipment. -->
        <SidebarNavGroup title="Profiles" icon="lucide:sliders-horizontal" :default-open="false">
          <SidebarNavItem title="Equipment" path="/profiles/equipment" icon="lucide:hard-drive" />
          <SidebarNavItem title="Mash Profiles" path="/profiles/mash" icon="lucide:thermometer" />
          <SidebarNavItem title="Water Profiles" path="/profiles/water" icon="lucide:droplets" />
          <SidebarNavItem title="Fermentation" path="/profiles/fermentation" icon="lucide:timer" />
        </SidebarNavGroup>

        <!-- Resources Section - now just References -->
        <SidebarNavItem title="References" path="/references" icon="lucide:bookmark" />

        <!-- Tools Section -->
        <SidebarNavGroup title="Tools" icon="lucide:wrench" :default-open="false">
          <SidebarNavItem title="Calculators" path="/tools" icon="lucide:calculator" />
          <SidebarNavItem title="Brewfather Import" path="/imports/brewfather" icon="lucide:file-up" />
        </SidebarNavGroup>

        <!-- Settings - always visible -->
        <div class="border-t border-border" :class="rail ? 'pt-1 mt-1 space-y-0.5' : 'pt-2 mt-2'">
          <SidebarNavItem title="Settings" path="/settings" icon="lucide:settings" />
          <!-- Admin only (#436). Hidden rather than disabled for a brewer:
               the page itself and the API both refuse anyway, so a link that
               only ever leads to "admins only" is noise. -->
          <SidebarNavItem
            v-if="isAdmin"
            title="Users"
            path="/users"
            icon="lucide:users" />
          <SidebarNavItem title="My Account" path="/account" icon="lucide:user" />
          <!-- The log is an admin's: the API answers 403 to a brewer and a
               viewer. Still shown when nobody is signed in at all, which is an
               install with auth switched off, where the API lets everyone in. -->
          <SidebarNavItem
            v-if="isAdmin || (identityKnown && !currentUser)"
            title="Activity Log"
            path="/log"
            icon="lucide:scroll-text" />
        </div>
      </nav>
    </ScrollArea>

    <!-- Footer -->
    <footer class="border-t border-border" :class="rail ? 'px-2 py-3' : 'p-3'">
      <div :class="rail ? 'space-y-0.5' : 'space-y-2'">
        <p v-if="currentUser && !rail" class="px-3 text-xs text-muted-foreground">
          Signed in as
          <span class="font-medium text-foreground">{{ currentUser.username }}</span>
          · {{ roleLabel(currentUser.role) }}
        </p>
        <button
          class="flex items-center gap-3 w-full py-2 pointer-coarse:min-h-10 text-sm rounded-md transition-colors hover:bg-accent hover:text-accent-foreground"
          :class="rail ? 'justify-center px-0' : 'px-3'"
          :title="rail ? (isDark ? 'Dark Mode' : 'Light Mode') : undefined"
          :aria-label="rail ? (isDark ? 'Dark Mode' : 'Light Mode') : undefined"
          @click="toggleDark()">
          <Icon :name="isDark ? 'lucide:moon' : 'lucide:sun'" class="w-4 h-4" />
          <span v-if="!rail">{{ isDark ? 'Dark Mode' : 'Light Mode' }}</span>
        </button>
        <button
          class="flex items-center gap-3 w-full py-2 pointer-coarse:min-h-10 text-sm rounded-md transition-colors hover:bg-accent hover:text-accent-foreground"
          :class="rail ? 'justify-center px-0' : 'px-3'"
          :title="rail ? 'Sign out' : undefined"
          :aria-label="rail ? 'Sign out' : undefined"
          @click="logout()">
          <Icon name="lucide:log-out" class="w-4 h-4" />
          <span v-if="!rail">Sign out</span>
        </button>
        <CheckDatabaseConnection :compact="rail" />
      </div>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { ScrollArea } from '@/components/ui/scroll-area'
import { roleLabel } from '@/composables/useCurrentUser'
import { useAiChat } from '@/composables/useAiChat'
import { useDarkMode } from '@/composables/useDarkMode'

const props = withDefaults(
  defineProps<{
    /** Folded to a column of icons (desktop only; the phone menu is always full). */
    rail?: boolean
    /** Show the fold/unfold button: the desktop sidebar, not the phone overlay. */
    collapsible?: boolean
  }>(),
  { rail: false, collapsible: false }
)
// Nav items and groups read this to drop their labels in the rail.
provide('sidebarRail', computed(() => props.rail))
const { toggle: toggleRail } = useSidebar()

const config = useRuntimeConfig()
const appVersion = config.public.appVersion
const gitSha = (config.public.gitSha as string) || ''
const buildDate = (config.public.buildDate as string) || ''
const gitShaShort = gitSha ? gitSha.slice(0, 7) : ''
const versionTitle = computed(() =>
  [
    gitSha ? `commit ${gitSha}` : '',
    buildDate ? `built ${new Date(buildDate).toLocaleString()}` : '',
  ]
    .filter(Boolean)
    .join(' · ') || `v${appVersion}`
)
const { logout } = useAuth()
const { loadStatus: loadAiStatus } = useAiChat()

// Who is signed in, for the Users link and the footer line (#436). The
// sidebar is on every page, so this is where the one `/auth/me` request of the
// session is made; `useCurrentUser` caches it in shared state.
const {
  user: currentUser,
  isAdmin,
  loaded: identityKnown,
  load: loadCurrentUser,
} = useCurrentUser()
onMounted(async () => {
  await loadCurrentUser()
  loadAiStatus()
})

// The theme itself is applied app-wide (plugins/darkMode.client.ts, #694);
// this is only its switch.
const { isDark, toggleDark } = useDarkMode()
</script>
