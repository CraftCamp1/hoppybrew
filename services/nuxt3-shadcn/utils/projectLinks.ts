/**
 * Links to the HoppyBrew project itself (#357): source, licence and the
 * donation page. Plain URLs only -- the app loads nothing from these sites;
 * they open only when the brewer clicks them.
 */
export const PROJECT_LINKS = {
  source: 'https://github.com/hoppybrew/hoppybrew',
  licence: 'https://github.com/hoppybrew/hoppybrew/blob/main/LICENSE.txt',
  /** Donations: once (manual renewal) or weekly, monthly or yearly. */
  liberapay: 'https://liberapay.com/asbjorn',
  /** The README's "Try it with demo data" section. */
  demoData: 'https://github.com/hoppybrew/hoppybrew#try-it-with-demo-data',
} as const
