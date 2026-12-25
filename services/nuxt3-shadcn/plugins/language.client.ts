import { tx } from '~/lib/translate'

/** What the build puts in the templates (i18n/templates.ts). */
export default defineNuxtPlugin((nuxtApp) => {
  nuxtApp.vueApp.config.globalProperties.$tx = tx
})
