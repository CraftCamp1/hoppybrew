import pkg from './package.json'
import { translateTemplates } from './i18n/templates'
import { COLOR_SCHEME_BOOT_SCRIPT } from './lib/colorScheme'
import { LANGUAGE_BOOT_SCRIPT } from './lib/translate'

export default defineNuxtConfig({
  // Pins Nitro/preset behaviour to what this build was tested with; move it
  // forward deliberately, not as a side effect of a dependency bump.
  compatibilityDate: '2026-12-01',
  // Nuxt 4 looks for the app in `app/` by default. This project keeps the
  // Nuxt 3 layout (pages/, components/, composables/... at the root), so the
  // source dir stays the project root: `~` and `@` keep meaning the root,
  // which is also what vitest.config.ts and tsconfig.json assume. `dir.app`
  // is where Nuxt would look for router.options.ts / spa-loading-template.html.
  srcDir: '.',
  dir: {
    app: 'app',
  },
  modules: [
    '@nuxtjs/tailwindcss',
    'shadcn-nuxt',
    '@nuxt/icon',
    '@vite-pwa/nuxt',
  ],
  // The module's Tailwind config viewer is a dev-server extra nobody here uses,
  // and the only thing that would run koa, which has an unfixed Host header
  // advisory (GHSA-hmmp-q352-cg4j). It was never part of the built app.
  tailwindcss: {
    viewer: false,
  },
  // The templates' English texts are looked up in the chosen language
  // (i18n/templates.ts, lib/translate.ts).
  vue: {
    compilerOptions: { nodeTransforms: [translateTemplates] },
  },
  // Icons are bundled, never fetched (#374).
  //
  // The old `nuxt-icon@0.6` ended its Icon.vue with a top-level
  // `await loadIcon(...)`, i.e. an HTTP call to api.iconify.design inside the
  // layout's Suspense boundary. Offline -- or merely on a slow link -- that
  // held the entire app at an empty comment node until the request timed out,
  // so every page of the app depended on a third-party CDN being reachable.
  //
  // `clientBundle` inlines the SVG path data of the icons this app uses into
  // the client chunk at build time. `scan` finds the names that appear as
  // literals in the sources (which is all of them -- every dynamic `:name`
  // binding resolves to a constant declared in the same file; the pinned list
  // in tests/icons is what keeps that true).
  //
  // `provider: 'none'` and `fallbackToApi: false` are the belt to that
  // braces: with no provider configured a name the bundle somehow missed
  // renders as nothing instead of becoming a network request, so "the app
  // works with the internet unplugged" is a property of the build rather than
  // a property of the scan being perfect.
  icon: {
    // `svg`, not the default `css`: every call site sizes its icon with
    // Tailwind `w-4 h-4` classes, and css mode's inline `width:1em;height:1em`
    // on the rendered <span> wins over them -- it would resize all ~840 icons
    // in the app. svg mode renders an inline <svg class="...">, which is the
    // shape nuxt-icon produced and what the existing markup is written for.
    mode: 'svg',
    provider: 'none',
    fallbackToApi: false,
    clientBundle: {
      // Not `scan: true`: that reads .vue files (and jsx/tsx/markdown/yaml)
      // only, so a name that appears nowhere but a .ts file is valid, passes
      // the icon-name test, and is still missing from the bundle -- a blank
      // gap in production. That is how the Trend and Notes tabs on the
      // fermentation page lost their glyphs: both are named in
      // composables/useFermentationSeries.ts. The glob below is the module's
      // default plus `ts` and `js`; test/icons/iconNames.spec.ts fails if a
      // source file type that names an icon is ever left out of it again.
      // A scanned word that is not a real glyph is skipped silently, so
      // reading more files cannot break the build, only complete the bundle.
      scan: {
        globInclude: ['**/*.{vue,jsx,tsx,md,mdc,mdx,yml,yaml,ts,js}'],
      },
      // About 250 glyphs from two collections (lucide and mdi; see
      // test/icons/iconNames.spec.ts); the limit is a guard against an
      // accidental whole-collection bundle, not a target.
      sizeLimitKb: 512,
    },
  },
  // Branded head: apple-touch-icon + favicons + theme-color so the installed app,
  // Safari home-screen icon, and Android browser chrome all show the hop mug
  // (the icon set is rendered from documents/images/brand/icon*.svg, the same
  // mug the nav shows; the bars and the splash screen are the menu's deep blue).
  app: {
    head: {
      title: 'HoppyBrew',
      meta: [
        { name: 'theme-color', content: '#12212f' },
        { name: 'apple-mobile-web-app-capable', content: 'yes' },
        { name: 'apple-mobile-web-app-status-bar-style', content: 'default' },
        { name: 'apple-mobile-web-app-title', content: 'HoppyBrew' },
      ],
      link: [
        { rel: 'apple-touch-icon', href: '/apple-touch-icon.png' },
        { rel: 'icon', type: 'image/png', sizes: '32x32', href: '/favicon-32x32.png' },
        { rel: 'icon', type: 'image/png', sizes: '16x16', href: '/favicon-16x16.png' },
        { rel: 'icon', type: 'image/x-icon', href: '/favicon.ico' },
        // Explicit manifest link in the SSR shell (the module doesn't inject one
        // under ssr:false). crossorigin=use-credentials is REQUIRED behind
        // Cloudflare Access: without it the manifest fetch omits the CF cookie,
        // CF returns its login page, and installability silently fails.
        { rel: 'manifest', href: '/manifest.webmanifest', crossorigin: 'use-credentials' },
      ],
      // The stored light/dark choice, applied in the shell before the first
      // paint of any page, /login included (#694; see lib/colorScheme.ts).
      // The same for the language, which the app's code needs from its first line.
      script: [
        { innerHTML: COLOR_SCHEME_BOOT_SCRIPT, tagPosition: 'head' },
        { innerHTML: LANGUAGE_BOOT_SCRIPT, tagPosition: 'head' },
      ],
    },
  },
  pwa: {
    registerType: 'prompt', // components/AppUpdateNotice.vue asks — never auto-reload mid-brew
    manifest: {
      name: 'HoppyBrew',
      short_name: 'HoppyBrew',
      description: 'Homebrewing recipes, batches, inventory, profiles and tools.',
      lang: 'en',
      theme_color: '#12212f',
      background_color: '#12212f',
      display: 'standalone',
      orientation: 'portrait',
      start_url: '/',
      scope: '/',
      // Hold the app's icon on a phone: straight to the camera button.
      shortcuts: [
        {
          name: 'Tasting Journal',
          short_name: 'Journal',
          url: '/library/journal',
          icons: [{ src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' }],
        },
      ],
      icons: [
        { src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' },
        { src: 'pwa-512x512.png', sizes: '512x512', type: 'image/png' },
        { src: 'maskable-512x512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
      ],
    },
    workbox: {
      // Precache only the hashed, immutable build assets + static icons.
      globPatterns: ['**/*.{js,css,html,ico,png,svg,woff2}', 'locales/*.json'],
      // SPA client routing: serve the app shell for navigations...
      navigateFallback: '/',
      // ...EXCEPT /api/**, which is never the app shell.
      //
      // This used to be commented "so CF can 302 it to the login page", which
      // was wrong in a way worth recording (GitHub #433). Cloudflare Access's
      // 302 points at another origin that sends no CORS headers, so `fetch` is
      // not allowed to follow it and throws instead — the redirect is never
      // *seen* by anyone. The only request on which a browser follows it and
      // shows the PIN page is a **top-level navigation**, and the only such
      // navigation this app makes is to `/api/reauth` (the "Sign in again"
      // button; see services/backend/api/endpoints/reauth.py). This denylist is
      // what keeps the cached shell off that path, which is the one place it
      // really matters.
      //
      // ...and EXCEPT /cdn-cgi/**, which belongs to Cloudflare, not to us.
      // After the PIN, Access sends the browser to
      // `/cdn-cgi/access/authorized?nonce=...` **on this hostname**; that
      // request is what sets the `CF_Authorization` cookie. It is a top-level
      // navigation inside this service worker's scope, so without this entry
      // the worker answered it with the cached shell: Cloudflare never saw the
      // callback, no cookie was set, the router had no such page and showed
      // its 404, and "Sign in again" could never succeed on a device whose
      // session had lapsed (seen on the owner's phone, 2026-12-07; the server
      // logged no `/api/reauth` hit at all, because the flow died one step
      // before it). `/cdn-cgi/access/logout` is the same kind of path.
      navigateFallbackDenylist: [/^\/api\//, /^\/cdn-cgi\//],
      // Nothing here caches at runtime, and that is deliberate for YouTube
      // too (the video library, #560): the IFrame API script
      // (www.youtube.com), the player (www.youtube-nocookie.com, a
      // cross-origin frame this worker never sees) and the thumbnails
      // (i.ytimg.com) match no route, so the browser fetches them itself and
      // the worker stores none of them. test/pwa/noRuntimeCache.spec.ts
      // fails if a caching handler is ever added here.
      runtimeCaching: [
        {
          // `request.mode !== 'navigate'` matters as much as the path does: a
          // navigation to /api/reauth must reach the network *as a navigation*.
          // If the service worker fetched it instead, the SW would follow the
          // 302 to Cloudflare's origin itself and hand back a response for the
          // wrong URL, so Access would lose the address it is meant to return
          // the user to. Unmatched means the browser navigates natively, which
          // is the whole mechanism.
          urlPattern: ({ url, request }) =>
            url.pathname.startsWith('/api/') && request.mode !== 'navigate',
          handler: 'NetworkOnly',
        },
      ],
      cleanupOutdatedCaches: true,
    },
    client: {
      installPrompt: true,
    },
    devOptions: {
      enabled: false, // don't run the SW in `nuxt dev`
    },
  },
  shadcn: {
    /**
     * Prefix for all the imported component
     */
    prefix: '',
    /**
     * Directory that the component lives in.
     * @default "./components/ui"
     */
    componentDir: './components/ui',
  },
  runtimeConfig: {
    public: {
      // Upstream for the dev-server /api proxy (server/routes/api/[...].ts).
      // Only the Nuxt dev server and the legacy standalone frontend container
      // read this; the one-app image has no Node server (#377).
      API_URL: process.env.NUXT_PUBLIC_API_URL || 'http://localhost:8000',
      // Browser-facing API base. Relative by default, so the API is always on
      // the page's own origin: that is what the one-app image serves, and it is
      // what the dev server proxies. A static build bakes this in at build
      // time, so the default has to be the correct value, not an env override.
      // Point it at an absolute backend URL only to talk to a remote API (then
      // that backend needs CORS_ORIGINS for this origin).
      API_BASE_URL: process.env.NUXT_PUBLIC_API_BASE_URL || '/api',
      // App version from package.json
      appVersion: pkg.version,
      // Build identity injected at build time (changes every deploy), so the
      // version badge reflects the actually-deployed build, not a static string.
      gitSha: process.env.NUXT_PUBLIC_GIT_SHA || '',
      buildDate: process.env.NUXT_PUBLIC_BUILD_DATE || '',
    },
  },
  vite: {
    define: {
      global: 'globalThis',
    },
    optimizeDeps: {
      include: ['xml2js', 'buffer'],
    },
    server: {
      fs: {
        allow: ['..'],
      },
    },
  },
  components: [
    {
      path: '~/components/recipe',
      pathPrefix: false,
    },
    {
      path: '~/components',
      pathPrefix: true,
    },
  ],
  nitro: {
    experimental: {
      wasm: true,
    },
    routeRules: {
      // Content-hashed, immutable build assets: cache aggressively. The hash in
      // each filename changes when contents change, so a long max-age is safe
      // and lets browsers/CDN (incl. Cloudflare) serve repeat navigations from
      // cache instead of revalidating every JS/CSS chunk.
      '/_nuxt/**': { headers: { 'cache-control': 'public, max-age=31536000, immutable' } },
      // HTML/document routes must always revalidate so a new deploy is picked up.
      '/**': { headers: { 'cache-control': 'no-cache' } },
      // #243: legacy duplicate pages removed — redirect old paths in case they
      // were bookmarked (canonical: beer-styles tree, recipes/newRecipe).
      '/styles': { redirect: '/beer-styles' },
      '/createRecipe': { redirect: '/recipes/newRecipe' },
      // /api/** is handled by server/routes/api/[...].ts (a runtime,
      // env-driven proxy to NUXT_PUBLIC_API_URL). A compiled routeRules proxy
      // can't read its target at runtime, so it previously lived here with a
      // hardcoded — and wrong — backend hostname. Removed in favour of the
      // server route so the API is reachable same-origin over HTTP and HTTPS.
    },
  },
  ssr: false,
})
