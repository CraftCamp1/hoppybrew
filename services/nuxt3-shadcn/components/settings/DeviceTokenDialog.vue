<template>
  <!-- Token shown once. Full-screen on a phone (#303): this is the one screen
       where something has to be read off accurately and retyped into another
       device, so it gets the whole display and big targets. -->
  <AlertDialog :open="!!issuedToken" @update:open="dismissToken">
    <AlertDialogContent
      class="w-full max-w-full h-[100dvh] overflow-y-auto rounded-none
             sm:h-auto sm:max-w-xl sm:rounded-lg"
    >
      <AlertDialogHeader>
        <AlertDialogTitle class="text-xl">
          Set up {{ issuedTokenDevice }}
        </AlertDialogTitle>
        <AlertDialogDescription>
          Enter these two things in the device's own settings page. The token
          is shown now and never again -- HoppyBrew only keeps a one-way hash
          of it. If you lose it, press "New token" to make another.
        </AlertDialogDescription>
      </AlertDialogHeader>

      <div class="space-y-6 py-4">
        <div class="space-y-2">
          <Label for="issued-url">Server URL</Label>
          <Input
            id="issued-url"
            :model-value="urlInfo.url"
            readonly
            class="h-12 font-mono text-sm"
            @focus="(event: FocusEvent) => (event.target as HTMLInputElement).select()"
          />
          <!-- The URL above is built from whatever address this
               page was opened on, unless the server says which address a
               device can reach (DEVICE_INGEST_BASE_URL). Opened through a
               public hostname behind a sign-in proxy, it is a URL no device
               can ever use, and saying nothing about that is how an evening
               goes into debugging a sensor that was set up exactly as the
               screen said. -->
          <div
            v-if="!urlInfo.reachableByDevice"
            class="rounded-md border border-amber-300 bg-amber-50 p-3
                   text-sm text-amber-900"
          >
            <p class="font-medium">
              Do not use the address above unless a device can reach it
              without signing in.
            </p>
            <p class="mt-1">
              You opened HoppyBrew at
              <span class="font-mono">{{ urlInfo.hostname }}</span>, which
              is not an address on your home network. If it goes through a
              sign-in proxy (Cloudflare Access, for example), a device cannot
              sign in there, so its readings would be turned away.
            </p>
            <p class="mt-1">
              Enter the server's address on your home network instead, in
              this shape:
            </p>
            <p class="mt-1 font-mono break-all">
              http://&lt;server's home address&gt;:&lt;port&gt;/api/ingest/ispindel
            </p>
            <p class="mt-1">
              To have this screen show that address, set
              <span class="font-mono">DEVICE_INGEST_BASE_URL</span> on the
              server.
            </p>
          </div>
          <p v-else-if="urlInfo.configured" class="text-xs text-gray-500 dark:text-gray-400">
            This is the address set on this server for devices
            (<span class="font-mono">DEVICE_INGEST_BASE_URL</span>).
          </p>
          <p v-else class="text-xs text-gray-500 dark:text-gray-400">
            This is the server's address on your home network, which is what
            the device needs. A public address behind a sign-in proxy would
            not work: a device cannot sign in to it.
          </p>
        </div>

        <div class="space-y-2">
          <Label for="issued-token">Token</Label>
          <Input
            id="issued-token"
            :model-value="issuedToken || ''"
            readonly
            class="h-12 font-mono text-sm"
            @focus="(event: FocusEvent) => (event.target as HTMLInputElement).select()"
          />
        </div>

        <p class="text-sm text-gray-500 dark:text-gray-400">
          On an iSpindel: Service Type "HTTP", Server URL as above, and the
          token in the Token field. Nothing else needs to change.
        </p>
      </div>

      <AlertDialogFooter>
        <AlertDialogAction class="h-12 w-full sm:w-auto" @click="dismissToken">
          I have copied it
        </AlertDialogAction>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>

<script setup lang="ts">
/**
 * The one-time token dialog on Settings: the device's
 * server URL and its plaintext token, shown once after a create or a
 * "New token". The token lives in the page only until this is dismissed.
 */
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import type { IngestUrlInfo } from '@/composables/useDevices'

defineProps<{
  /** The plaintext token; the dialog is open while it is set. */
  issuedToken: string | null
  /** The device's name, for the title. */
  issuedTokenDevice: string
  urlInfo: IngestUrlInfo
}>()

const emit = defineEmits<{
  dismiss: []
}>()

const dismissToken = () => emit('dismiss')
</script>
